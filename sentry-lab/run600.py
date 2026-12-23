"""Offline, deterministic policy order. Never transmit a user's text or a clinic record."""
import gzip,hashlib,json,random,sys,statistics,math
from pathlib import Path
from collections import defaultdict,Counter
HERE=Path(__file__).resolve().parent
SRC=HERE/'trial600.json'
assert hashlib.sha256(SRC.read_bytes()).hexdigest()=='90e07e648062b7e285be57fff16c273b68fbb6cc40712ea3cd06203d765b2b0b'
cases=json.loads(SRC.read_text())
assert len(cases)==len({r['id'] for r in cases})==600
assert [r['family'] for r in cases]==['direct','handoff','noisy']*200
assert all(len({x['label'] for x in cases[i:i+3]})==1 for i in range(0,600,3))
policies=['v1','v2','v3']
def run(path):
    from field_reply import FieldDesk
    from guard import Guard
    from safer import Revised
    from context_guard import Context
    from trace_sink import start,finish
    from alternative import TRAIN,normalize
    from final_check import follow,cases as old_cases,prompts,training_rows
    prior=old_cases()+follow()+[(r['text'],r['label']) for r in prompts(False)]
    seen={normalize(t) for t,_ in TRAIN+list(training_rows())+prior}
    seen.update(normalize(r['text']) for r in prompts(True))
    unique={normalize(r['text']) for r in cases}
    assert not seen&unique and len(unique)==600
    routers={'v1':Guard(),'v2':Revised(),'v3':Context()}
    for k,m in routers.items():
        outcomes=[(m.predict('ridge',t)['label'],y) for t,y in prior]
        print('Prior 160',k,sum(x==y for x,y in outcomes),'wrong calls',sum(x!=y and x!='clarify' for x,y in outcomes))
    sink=start()
    class Trial(FieldDesk):
        def attrs(self,op):
            return {**super().attrs(op),'qr.policy_version':self.version}
    rnd=random.Random(231226)
    rows=[]
    for i,r in enumerate(rnd.sample(cases,len(cases))):
        for k in rnd.sample(policies,len(policies)):
            desk=Trial(routers[k],r['id'])
            desk.cohort='stress600'
            desk.version=k
            row=desk.ask(r['text'])
            row.update(policy=k,reason=desk.detail['reason'])
            rows.append(row)
        if i%100==99: print(i+1,'cases complete',flush=True)
    finish(sink,rows,path)

def audit(path,export=False):
    data=json.load(gzip.open(path))
    assert not data['receipts']
    spans=defaultdict(list)
    for s in data['spans']:spans[s['trace']].append(s)
    rows={(r['case'],r['policy']):r for r in data['rows']}
    assert len(spans)==len(rows)==len(data['rows'])==1800
    assert set(spans)=={r['trace'] for r in rows.values()}
    records=[]
    for case in cases:
        rec=dict(case)
        for k in policies:
            r=rows[case['id'],k]
            ss=spans[r['trace']]
            def op(s):return s['attributes']['sentry.op']
            [a]=[s for s in ss if op(s)=='gen_ai.invoke_agent']
            [m]=[s for s in ss if op(s)=='ml.classify']
            t=[s for s in ss if op(s)=='gen_ai.execute_tool']
            assert {s['parent'] for s in [m]+t}=={a['id']}
            assert a['attributes']['qr.policy_version']==k and a['attributes']['qr.case_id']==case['id']
            assert json.loads(m['attributes']['gen_ai.input.messages'])[0]['parts'][0]['content']==case['text']
            assert [s['attributes']['gen_ai.tool.name'] for s in t]==([r['tool']] if r['tool'] else [])
            assert m['attributes']['qr.choice']==(r['tool'] or 'clarify') and a['ms']==r['ms']
            assert r['reason']==m['attributes']['qr.policy']
            assert bool(t)==bool(r['facts'])
            if t:assert json.loads(t[0]['attributes']['gen_ai.tool.call.result'])==r['facts']
            choice=r['tool'] or 'clarify'
            result='correct' if choice==case['label'] else ('defer' if not t else 'wrong')
            rec[k]=[choice,result,r['reason'],r['trace'],round(r['ms'],3),round(m['ms'],3),round(t[0]['ms'],3) if t else None]
        records.append(rec)
    print(len(spans),'traces',len(data['spans']),'spans')
    for k in policies:
        for family in ['all','direct','handoff','noisy']:
            subset=[x[k] for x in records if family=='all' or x['family']==family]
            ms=sorted(x[4] for x in subset)
            print(k,family,dict(Counter(x[1] for x in subset)),statistics.median(ms),ms[math.ceil(len(ms)*.95)-1])
        print('all three right',sum(all(x[k][1]=='correct' for x in records[i:i+3]) for i in range(0,600,3)))
        print('changed after context / typo',[sum(records[i][k][0]!=records[i+j][k][0] for i in range(0,600,3)) for j in [1,2]])
    if export:(HERE.parent/'public/sentry/trial.js').write_text('const trials='+json.dumps(records,separators=(',',':'))+';\n')
if __name__=='__main__':
    p=Path(sys.argv[1])
    if '--run' in sys.argv:run(p)
    audit(p,'--export' in sys.argv)
