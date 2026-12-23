"""Compare fixed policies and validate the resulting Sentry SDK traces, offline."""
from unseen import cases,HERE,Guard,FieldDesk,normalize,TRAIN,training_rows,prompts,start,finish,LABELS
from safer import Revised
import sys,statistics,json,gzip,hashlib
from pathlib import Path
def follow():
    f=HERE/'follow32.txt'
    assert hashlib.sha256(f.read_bytes()).hexdigest()=='80476102b22c604c0623e939303e2e3415704e7bc8437526e3ac378cf50be008'
    seen={normalize(q) for q,_ in TRAIN+list(training_rows())+cases()}
    seen.update(normalize(r['text']) for dev in (True,False) for r in prompts(dev))
    rows=[]
    for l in f.read_text().splitlines():
        if l.startswith('['):label=l[1:-1]
        else:
            assert normalize(l) not in seen
            seen.add(normalize(l))
            rows.append((l,label))
    assert len(rows)==32 and all(sum(y==k for x,y in rows)==8 for k in LABELS)
    return rows
def run(path):
    sets={'F':follow(),'U':cases(),'Q':[(r['text'],r['label']) for r in prompts(False)]}
    policies={'original':Guard(),'revised':Revised()}
    rows=[]
    sink=start()
    for name,tests in sets.items():
        for i,(question,y) in enumerate(tests,1):
            for key,model in policies.items():
                if key=='original' and name!='F':continue
                desk=FieldDesk(model,f'{name}{i:02}')
                desk.cohort=name+'-'+key
                r=desk.ask(question)
                r.update(expected=y,reason=desk.detail['reason'],policy=key)
                rows.append(r)
    data=finish(sink,rows,path)
    for row in rows:
        spans=[s for s in data['spans'] if s['trace']==row['trace']]
        calls=[s['attributes']['gen_ai.tool.name'] for s in spans if s['attributes']['sentry.op']=='gen_ai.execute_tool']
        assert calls==([row['tool']] if row['tool'] else [])
    for k in ('original','revised'):
        for name in sets:
            part=[r for r in rows if r['case'][0]==name and r['policy']==k]
            if not part: continue
            errors=[r for r in part if (r['tool'] or 'clarify')!=r['expected']]
            print(k,name,len(part)-len(errors),len(part),sum(bool(r['tool']) for r in errors),'wrong calls',statistics.median(r['ms'] for r in part),[(r['case'],r['tool'],r['reason']) for r in errors])
if __name__=='__main__':run(Path(sys.argv[1]))
