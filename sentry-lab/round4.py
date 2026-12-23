"""Run locked evaluation. Local-only SDK capture, no patient data. Labels joined after inference."""
import json,random,sys,gzip,hashlib,statistics
from pathlib import Path
from collections import defaultdict,Counter
from proposal4 import V4,development,HERE,normalize,LABELS
from safer import Revised
from compare import training_rows
from trace_sink import start,finish
from field_reply import FieldDesk
from math import comb
variants=('joined','base','candidate')
def getdata():
    data=json.loads((HERE/'independent.json').read_text())
    reader=json.loads((HERE/'second_reader.json').read_text())
    assert len(data)==160 and set(reader)=={x['id'] for x in data}
    assert all(x['label'] in LABELS and reader[x['id']] in LABELS for x in data)
    old=json.loads((HERE/'trial600.json').read_text())
    seen={normalize(t) for t,_ in development()+list(training_rows())}
    seen.update(normalize(x['text']) for x in old)
    for r in data:
        key=normalize(r['text'])
        r['duplicate']=key in seen
        seen.add(key)
        r['reader']=reader[r['id']]
    return data
def query(x,key):
    return (x['note']+' ' if key=='joined' else '')+x['text']
class Round(FieldDesk):
    def attrs(self,op):
        return {**super().attrs(op),'qr.release':self.release,'qr.experiment':'reception'}
def run(path):
    if path.exists():raise FileExistsError(path)
    old=Revised()
    models={'joined':old,'base':old,'candidate':V4()}
    rng=random.Random(4412)
    rows=[]
    inputs=[(x['id'],k,query(x,k)) for x in getdata() for k in variants]
    sink=start()
    for ident,k,t in rng.sample(inputs,len(inputs)):
        d=Round(models[k],ident)
        d.cohort='reader-'+k
        d.release=k
        result=d.ask(t)
        result.update(release=k,reason=d.detail['reason'])
        rows.append(result)
    finish(sink,rows,path)
def score(data,k,which):
    wrong=sum(x[k]!='clarify' and x[k]!=x[which] for x in data)
    defer=sum(x[k]=='clarify' and x[k]!=x[which] for x in data)
    return [len(data)-wrong-defer,wrong,defer]
def audit(path,export):
    data=getdata()
    with gzip.open(path) as f:rec=json.load(f)
    assert not rec['receipts']
    spans=defaultdict(list)
    for s in rec['spans']:spans[s['trace']].append(s)
    rows={(r['case'],r['release']):r for r in rec['rows']}
    assert len(spans)==len(rows)==len(rec['rows'])==480
    assert set(spans)=={r['trace'] for r in rows.values()}
    print('runs',len(spans),'spans',len(rec['spans']))
    for x in data:
        for k in variants:
            row=rows[x['id'],k]
            ss=spans[row['trace']]
            def pick(op):return [s for s in ss if s['attributes']['sentry.op']==op]
            [a]=pick('gen_ai.invoke_agent')
            [m]=pick('ml.classify')
            tools=pick('gen_ai.execute_tool')
            assert a['attributes']['qr.release']==k and a['attributes']['qr.case_id']==x['id']
            assert json.loads(m['attributes']['gen_ai.input.messages'])[0]['parts'][0]['content']==query(x,k)
            assert all(s['parent']==a['id'] for s in [m]+tools)
            assert [s['attributes']['gen_ai.tool.name'] for s in tools]==([row['tool']] if row['tool'] else [])
            assert m['attributes']['qr.choice']==(row['tool'] or 'clarify')
            assert bool(row['facts'])==bool(tools)
            if tools:assert json.loads(tools[0]['attributes']['gen_ai.tool.call.result'])==row['facts']
            x[k]=row['tool'] or 'clarify'
            x[k+'Trace']=row['trace']
            x[k+'Ms']=row['ms']
            x[k+'Reason']=row['reason']
    usable=[x for x in data if not x['duplicate']]
    print('primary N',len(usable),'excluded',[x['id'] for x in data if x['duplicate']])
    print('disagreements',[x['id'] for x in usable if x['reader']!=x['label']])
    stats={key:{k:score(usable,k,key) for k in variants} for key in ('label','reader')}
    for key,r in stats.items():
        print(key,r)
        wins=sum(x['candidate']==x[key]!=x['base'] for x in usable)
        losses=sum(x['candidate']!=x[key]==x['base'] for x in usable)
        print('paired gains/losses',wins,losses)
    for k in variants:print(k,'p50 ms',statistics.median(x[k+'Ms'] for x in usable))
    print('candidate wrong IDs',[(x['id'],x['candidate'],x['label']) for x in usable if x['candidate']!='clarify' and x['candidate']!=x['label']])
    deploy=stats['label']['candidate'][0]>stats['label']['base'][0] and all(s['candidate'][1]<=s['base'][1] and s['candidate'][0]>=s['base'][0] for s in stats.values())
    retained='v4' if deploy else 'v2'
    print('selection',retained)
    if export:
        file=HERE.parent/'public/sentry/round.js'
        payload=dict(rows=data,retained=retained,stats=stats)
        file.write_text('const round='+json.dumps(payload,separators=(',',':'))+';\n')
if __name__=='__main__':
    path=Path(sys.argv[1])
    if '--run' in sys.argv:run(path)
    audit(path,'--export' in sys.argv)
