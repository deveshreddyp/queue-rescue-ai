"""Run only built-in synthetic cases. Each turn receives its own trace and each dialogue its own conversation ID."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
from statistics import median
from math import ceil
from hashlib import sha256
import time
import telemetry
from agent import Agent, NET, p, MODES, dashboard, facts, compact
from router import WEIGHTS

CASE=p.Scenario(delay=120,deadlines={'14':210})
ASK='Find extra cover'
TURNS=[ASK,'Try later','Try later']
VARIANTS=[
    ('find_cover',[ASK,'Please find spare cover','Get extra cover for us','Can we find extra help']),
    ('next_cover',['Try later','That is too early','Can we try later please?','The next opening please']),
    ('check_queue',['How many visits fit?','Check this queue','How many fit now?','Current queue status']),
]

def write(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

def ablation():
    """Equal length word swaps on identical facts. These are direct model probes, not agent turns."""
    s,result=dashboard(CASE,'find_cover')
    f=facts('find_cover',result['plans'][s.plan],result['offer'])
    body=compact(dict(**f,dashboard=result))
    short=compact(f)
    n=body.count('minutes later')
    variants={'original':body,'reworded':body.replace('minutes later','minutes afterward'),
              'facts':short,'repeat_later':short+' minutes later'*n,'repeat_afterward':short+' minutes afterward'*n}
    outputs={k:NET.generate(ASK+' tool '+v) for k,v in variants.items()}
    sweep=[]
    for count in range(n+1):
        sweep.append([count]+[NET.generate(ASK+' tool '+short+(' minutes '+word)*count)['tokens'][1] for word in ('later','afterward')])
    return dict(repeats=n,outputs=outputs,sweep=sweep)

def join(rows,transport):
    spans=telemetry.extract(transport)
    by_trace={}
    for span in spans:
        by_trace.setdefault(span['trace'],[]).append(span)
    assert len(rows)==len(set(r['trace'] for r in rows))
    for row in rows:
        group=by_trace[row['trace']]
        root,agent,*children=group
        assert root['parent'] is None and agent['parent']==root['id']
        assert agent['attributes']['sentry.op']=='gen_ai.invoke_agent'
        assert all(c['parent']==agent['id'] and c['status']=='ok' for c in children)
        assert [s['attributes']['sentry.op'] for s in children]==(['gen_ai.chat','gen_ai.execute_tool','gen_ai.chat'] if row['tool'] else ['gen_ai.chat'])
        assert all(c['attributes']['gen_ai.conversation.id']==agent['attributes']['gen_ai.conversation.id'] for c in children)
        for name in ('input','output'):
            assert row[name]==sum(c['attributes'].get('gen_ai.usage.'+name+'_tokens',0) for c in children)
        row.update(ms=agent['ms'],tool_ms=sum(c['ms'] for c in children if c['attributes']['sentry.op']=='gen_ai.execute_tool'))
    return spans

def showcase(send=False,outdir='results'):
    path=Path(outdir)
    path.mkdir(exist_ok=True,parents=True)
    transport=telemetry.setup(send)
    rows=[]
    for mode in MODES:
        agent=Agent(CASE,mode)
        for q in TURNS[:1] if mode!='focused' else TURNS:
            rows.append(agent.ask(q))
    spans=join(rows,transport)
    assert len(spans)==len(rows)*5
    assert not rows[0]['facts'] and rows[1]['facts']==rows[2]['facts']
    assert [r['facts']['slots'] for r in rows[2:]]==[[30],[60],[90]]
    assert len({s['attributes'].get('gen_ai.conversation.id') for s in spans if s['name'].startswith('invoke_agent')})==3
    write(path/'showcase.json',dict(target='Sentry transport requested, verify receipt separately' if send else 'offline SDK capture',
          weights_sha256=sha256(WEIGHTS.read_bytes()).hexdigest(),turns=rows,spans=spans))
    for row in rows:
        print(row['mode'],row['question'],row['trace'],row['input'],row['reply'])
    return rows

def states():
    rng=Random(231226)
    for i in range(96):
        if i==0:
            yield CASE.model_copy(deep=True)
            continue
        yield p.Scenario(delay=rng.randrange(21)*15,request_from=rng.choice([0,0,30,60,90,180,300]),
                 cover=i%13!=0,plan=rng.choice(['balanced','balanced','stable','continuity']),
                 declined=rng.sample(range(1,19),rng.randrange(4)),locked=rng.sample(range(1,19),rng.randrange(3)),
                 deadlines={str(rng.randrange(1,19)):rng.randrange(8,21)*15 for _ in range(rng.randrange(4))},
                 extra=rng.sample([n for n in range(0,300,15) if n not in p.COVER],rng.randrange(3)),
                 protect=i%8==0)

def summarize(rows):
    times=sorted(r['ms'] for r in rows)
    return dict(turns=len(rows),correct=sum(r['match'] for r in rows),
                reviews=sum(r['facts'] is None for r in rows),
                wrong=sum(not r['match'] and r['facts'] is not None for r in rows),
                tokens_in=sum(r['input'] for r in rows),tokens_out=sum(r['output'] for r in rows),
                median_in=median(r['input'] for r in rows),median_ms=round(median(times),3),
                p95_ms=round(times[ceil(.95*len(times))-1],3),median_tool_ms=round(median(r['tool_ms'] for r in rows),3))

def study(outdir='results'):
    path=Path(outdir); path.mkdir(exist_ok=True,parents=True)
    transport=telemetry.setup(False)
    swaps=ablation()
    # Warm up all paths. Every measured call gets its own cold conversation.
    for mode in MODES:
        Agent(CASE,mode).ask(ASK)
    rows=[]; rng=Random(240)
    for i,state in enumerate(states()):
        tool,questions=VARIANTS[i%3]
        q=questions[(i//3)%len(questions)]
        ref,payload=dashboard(state,tool)
        expect=facts(tool,payload['plans'][ref.plan],payload['offer'])
        for mode in rng.sample(MODES,len(MODES)):
            a=Agent(state,mode)
            row=a.ask(q)
            row.update(case=i,expected_tool=tool,expected=expect,match=(row['tool']==tool and row['facts']==expect and a.state==ref))
            rows.append(row)
    join(rows,transport)
    result={m:summarize([r for r in rows if r['mode']==m]) for m in MODES}
    write(path/'study.json',dict(seed=231226,metrics=result,word_swap=swaps))
    write(path/'trials.json',rows)
    print(json.dumps(result,indent=2))
    for mode in MODES:
        failures=[r for r in rows if r['mode']==mode and not r['match']]
        print(mode,Counter((r['question'],r['decisions'][-1][1]) for r in failures).most_common(5))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--send',action='store_true',help='Request export of 5 fixed synthetic turns to your Sentry Cloud project. No benchmarks.')
    parser.add_argument('--study',action='store_true',help='Run the local A/B/C test.')
    args=parser.parse_args()
    if args.send and args.study:
        parser.error('Study is offline only. Run separately.')
    if args.study:
        study()
    elif args.send:
        showcase(True,'remote-run')
        print('Check Sentry for these IDs. A successful flush alone cannot establish receipt.')
    else:
        showcase()
