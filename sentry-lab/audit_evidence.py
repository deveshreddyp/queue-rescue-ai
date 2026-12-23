"""No dependencies. Validate the SDK export and regenerate the inspectable replay."""
import json
import gzip
import hashlib
from collections import defaultdict,Counter
from pathlib import Path
from statistics import median
import math
import sys

BASE=Path(__file__).resolve().parent
GET=BASE/'results'
KEYS=('desk','ridge','mini','qwen')
NAMES=('Original Desk','Word + character','MiniLM','Qwen2.5 0.5B')
if not __debug__:
    raise RuntimeError('Run without -O')

def load(name):
    with gzip.open(GET/(name+'.json.gz'),'rt') as f: return json.load(f)

def check(a,cloud=True):
    rows,spans=a['rows'],a['spans']
    ids={s['id'] for s in spans}
    assert len(ids)==len(spans) and len({r['trace'] for r in rows})==len(rows)
    assert {r['trace'] for r in rows}=={s['trace'] for s in spans}
    receipts=a['receipts']
    if cloud:
        assert receipts and all(b['status']==200 for b in receipts)
        assert sorted(ids)==sorted(i for b in receipts for i in b['span_ids'])
    else:
        assert not receipts
    by_trace=defaultdict(list)
    for s in spans: by_trace[s['trace']].append(s)
    for r in rows:
        trace=by_trace[r['trace']]
        root,agent,first,*rest=trace
        assert not root['parent'] and agent['parent']==root['id'] and first['parent']==agent['id']
        assert agent['attributes']['sentry.op']=='gen_ai.invoke_agent'
        assert agent['ms']==r['ms']
        assert all(s['status']=='ok' and s['ms']>=0 for s in trace)
        assert json.loads(agent['attributes']['gen_ai.input.messages'])[0]['parts'][0]['content']==r['question']
        assert json.loads(agent['attributes']['gen_ai.output.messages'])[0]['parts'][0]['content']==r['reply']
        for d in ['input','output']:
            assert sum(s['attributes'].get('gen_ai.usage.'+d+'_tokens',0) for s in trace)==r[d]
        if r['tool']:
            assert rest[0]['attributes']['gen_ai.tool.name']==r['tool']
            assert rest[0]['parent']==agent['id']==rest[-1]['parent']
            assert rest[-1]['attributes']['qr.phase']=='render'
            if r.get('facts'): assert json.loads(rest[0]['attributes']['gen_ai.tool.call.result'])==r['facts']
        else: assert not rest and r['facts'] is None
        if 'key' in r:
            assert first['attributes']['qr.router']==r['key']
            assert agent['attributes']['qr.case_id']==r['case']
            assert len(rest)==(2 if r['tool'] else 0)
            assert r['prediction']==(r['tool'] if r['facts'] else 'clarify')
            if r['expected']=='clarify' and r['tool']: assert r['prediction']!='clarify'
        else:
            assert len(rest)==3 and rest[1]['parent']==rest[0]['id']
            assert rest[1]['attributes']['qr.body_sha256']==r['wire_sha256']
            assert r['status']==200  # http.* attributes are omitted from the public span copy
            assert r['equal'] and r['witness']['after']==r['witness']['after_bound']
    return by_trace

def summary(rows,k):
    rr=[r for r in rows if r['key']==k]
    times=sorted(r['ms'] for r in rr)
    ok=sum(r['expected']==r['prediction'] for r in rr)
    wrong=sum(r['tool'] is not None and r['tool']!=r['expected'] for r in rr)
    abstain=sum(not r['tool'] and r['expected']!='clarify' for r in rr)
    rendering=sum(r['tool'] is not None and r['tool']==r['expected'] and not r['facts'] for r in rr)
    assert ok+wrong+abstain+rendering==len(rr)
    return dict(matches=ok,wrong_calls=wrong,unneeded_clarifications=abstain,
        blocked_correct_calls=rendering,correct_refusals=sum(not r['tool'] and r['expected']=='clarify' for r in rr),
        median_ms=round(median(times),2),p95_ms=round(times[math.ceil(len(rr)*.95)-1],2))

def build():
    test=BASE/'blind.json'
    assert hashlib.sha256(test.read_bytes()).hexdigest()=='b27ab590868b3e975f410c98a377ee61765b9ad120608a3faa05fa4d1f558e37'
    cases=json.loads(test.read_bytes())
    assert Counter(r['label'] for r in cases)=={'clarify':20,'find_cover':20,'next_cover':20,'check_queue':20}
    assert len(set(r['text'] for r in cases))==80
    live,dev,a=map(load,('hosted','development','holdout'))
    original=json.loads((GET/'sentry-run.json').read_text())
    assert len(original['turns'])==5
    assert [len(b['rows']) for b in (live,a)]==[12,320]
    assert [sum(bool(r['tool']) for r in group) for group in
            (original['turns'],live['rows'],a['rows'])]==[5,12,249]
    check(live)
    check(dev,False)
    spans=check(a)
    assert len(live['rows'])==12 and len(dev['rows'])==96 and len(a['rows'])==320
    assert len({r['trace'] for b in (live,dev,a) for r in b['rows']})==428
    for j in range(0,12,2):
        x,y=sorted(live['rows'][j:j+2],key=lambda r:r['mode'])
        assert x['wire_sha256']==y['wire_sha256'] and x['delay']==y['delay']
        assert x['mode']=='dashboard' and x['reason']=='render_mismatch'
        assert y['mode']=='projected' and y['facts']
    assert len({r['wire_sha256'] for r in live['rows']})==6
    score={k:summary(a['rows'],k) for k in KEYS}
    report=dict(holdout=score,development={k:summary(dev['rows'],k) for k in KEYS},
        cloud_traces=len(live['rows'])+len(a['rows']),cloud_spans=len(live['spans'])+len(a['spans']),
        counts={k:len(b['spans']) for k,b in [('hosted',live),('development',dev),('holdout',a)]},
        receipts=len(live['receipts'])+len(a['receipts']))
    field=load('field')
    assert not field['receipts'] and len(field['rows'])==80
    assert len({r['trace'] for r in field['rows']})==80
    assert {r['trace'] for r in field['rows']}=={s['trace'] for s in field['spans']}
    typed={r['case']:r for r in field['rows']}
    assert sum(r['match'] for r in typed.values())==69
    for c in cases:
        runs=c['runs']={}
        for r in a['rows']:
            if r['case']!=c['id']: continue
            assert r['expected']==c['label'] and r['question']==c['text']
            runs[r['key']]={**{k:r[k] for k in ('prediction','trace','reply','ms','tool','input','output')},
                'reason':r['selection']['reason'] if r.get('reason') in (None,'clarify') else r['reason'],
                'spans':[dict(name=s['name'],ms=s['ms']) for s in spans[r['trace']]]}
        assert set(runs)==set(KEYS)
        fixed=typed[c['id']]
        assert fixed['tool']==runs['ridge']['tool']
        assert fixed['expected']==c['label'] and fixed['match']==((fixed['tool'] or 'clarify')==c['label'])
        c['direct']=fixed['reply']
    assert {c['id'] for c in cases if c['direct']!=c['runs']['ridge']['reply'] and c['runs']['ridge']['tool']}=={'Q09'}
    control=json.loads((GET/'positions.json').read_text())
    assert len(control)==12 and sum(r['qwen']['selected']=='B' for r in control)==11
    assert all(r['order']['ABCD'.index(r['qwen']['selected'])]==r['qwen']['label'] for r in control)
    for item in json.loads((GET/'render.json').read_text()):
        assert item['qwen']['label']=='next_cover'
    assert sum(r['selection'].get('selected')=='B' for r in a['rows'] if r['key']=='qwen')==69
    models=[dict(key=k,name=n) for k,n in zip(KEYS,NAMES)]
    return report,dict(models=models,cases=cases)

if __name__=='__main__':
    report,table=build()
    js='const BENCH='+json.dumps(table,ensure_ascii=False,separators=(',',':'))+';\n'
    out=BASE.parent/'public'/'sentry'/'bench.js'
    summary_path=GET/'scores.json'
    if sys.argv[1:]==['--build']:
        out.write_text(js,encoding='utf8')
        summary_path.write_text(json.dumps(report,indent=2)+'\n')
    else:
        assert not sys.argv[1:]
        assert json.loads(summary_path.read_text())==report
        if out.exists(): assert out.read_text(encoding='utf8')==js
    print('Cloud HTTP receipts verified for',report['cloud_traces'],'traces and',report['cloud_spans'],'spans')
    for k,s in report['holdout'].items(): print(k,s)
