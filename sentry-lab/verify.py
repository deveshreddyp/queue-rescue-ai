"""Audit saved evidence with the Python standard library only. Never contacts Sentry."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
import json
import gzip
from pathlib import Path
from statistics import median

BASE = Path(__file__).resolve().parent
if not __debug__:
    raise RuntimeError("Run without -O to enable evidence checks.")

def read(relative):
    # Local reruns write ordinary JSON. The larger original records are gzipped.
    path = BASE/relative
    if path.exists():
        return json.loads(path.read_bytes())
    with gzip.open(str(path) + '.gz', 'rt', encoding='utf-8') as stream:
        return json.load(stream)

def validate_traces(batch):
    groups = defaultdict(list)
    for s in batch['spans']:
        groups[s['trace']].append(s)
    turns = batch['turns']
    assert len(turns) == len(groups) == len({t['trace'] for t in turns})
    by_trace = {}
    for t in turns:
        group = groups[t['trace']]
        root, agent, *ops = group
        assert not root['parent'] and agent['parent']==root['id']
        assert all(o['parent']==agent['id'] for o in ops)
        assert all(s['status']=='ok' for s in group)
        kind = lambda s: s['attributes']['sentry.op']
        assert [kind(s) for s in group] == ['task','gen_ai.invoke_agent','gen_ai.chat'] + (
            ['gen_ai.execute_tool','gen_ai.chat'] if t['tool'] else [])
        assert len({o['attributes']['gen_ai.conversation.id'] for o in group[1:]})==1
        for direction in ['input','output']:
            assert t[direction] == sum(op['attributes'].get(f'gen_ai.usage.{direction}_tokens',0) for op in ops)
        if t.get('reason'):
            assert agent['attributes']['qr.review_reason'] == t['reason']
        assert agent['attributes']['qr.review'] == (t['facts'] is None)
        if t['tool']:
            assert ops[1]['attributes']['gen_ai.tool.name']==t['tool']
        by_trace[t['trace']] = group
    return by_trace

def main():
    pinned = {
        'planner.py':'68e9d6f9b45cf0cb083ae0ee8b4a645cf6c4f76ae5f94875382bea74ff34b350',
        'commands.py':'69922042ecf4f6d6d1621b7aa6f952914d0796684029b162b2a0ab6f87490bd6',
        '__init__.py':'85156911b7c51bd2d10d214b0faa9d1123ad124d051e100c2fbd9054dafb1e34',
    }
    for filename, digest in pinned.items():
        assert sha256((BASE/'rescue'/filename).read_bytes()).hexdigest() == digest
    demo = read('results/showcase.json')
    more = read('results/followup.json')
    digest = sha256((BASE/'desk.npz').read_bytes()).hexdigest()
    assert digest == demo['weights_sha256'] == more['weights_sha256']
    assert sha256((BASE/'fresh_prompts.json').read_bytes()).hexdigest() == more['prompts_sha256']
    validate_traces(demo)
    example = read('results/sentry-run.json')
    assert example['weights_sha256']==digest
    index = validate_traces(example)
    turns = example['turns']
    assert len(index)==5 and len(example['spans'])==25
    baseline = index[turns[0]['trace']]
    assert baseline[1]['attributes']['qr.blocked']
    assert baseline[3]['attributes']['qr.minutes_later']==49
    assert baseline[3]['attributes']['qr.payload_bytes']==22675
    assert len(baseline[3]['attributes']['gen_ai.tool.call.result'].encode())==115
    assert turns[0]['input']==9235 and turns[2]['input']==57
    assert len({index[t['trace']][1]['attributes']['gen_ai.conversation.id'] for t in turns[2:]})==1
    assert sum(t['input']+t['output'] for t in turns[2:])==185
    assert [t['facts']['slots'] for t in turns[2:]]==[[30],[60],[90]]
    print('Five recorded traces, 25 spans. First turn 9,235 -> 57 input tokens.')
    raw = read('results/trials.json')
    metrics = read('results/study.json')['metrics']
    assert len(raw) == 288
    outcomes = Counter(r['decisions'][-1][1] for r in raw
                       if r['mode'] == 'dashboard' and r['tool'])
    assert outcomes == {'next_cover':43, 'find_cover':36, 'clarify':9}
    print('After 88 successful tools on the baseline:', dict(outcomes))
    for mode, ref in metrics.items():
        rows = sorted((r for r in raw if r['mode']==mode),key=lambda r:r['case'])
        assert [r['case'] for r in rows] == list(range(96))
        if mode=='dashboard':
            pairs=[(r['question'],r['expected_tool'],r['expected']) for r in rows]
        assert [(r['question'],r['expected_tool'],r['expected']) for r in rows]==pairs
        assert all(r['match']==(r['tool']==r['expected_tool'] and r['facts']==r['expected']) for r in rows)
        times = sorted(r['ms'] for r in rows)
        matched = sum(r['match'] for r in rows)
        assert matched == ref['correct']
        assert median(r['input'] for r in rows)==ref['median_in']
        assert round(median(times),3)==ref['median_ms']
        assert round(times[ceil(.95*len(rows))-1],3)==ref['p95_ms']
        assert sum(r['input'] for r in rows)==ref['tokens_in']
        assert sum(r['output'] for r in rows)==ref['tokens_out']
        assert sum(bool(r['tool']) for r in rows)==88
        assert {r['question'] for r in rows if r['tool'] is None}=={'Can we find extra help'}
        print(mode, matched, 'matches,',ref['median_ms'],'ms median,',ref['p95_ms'],'ms p95')
    repeat = read('results/repeat/trials.json')
    stats = read('results/repeat/study.json')['metrics']
    assert len(repeat)==len(raw)==288
    for a,b in zip(raw,repeat):
        for k in ('case','mode','tool','decisions','input','output','bytes','facts','expected','match'):
            assert a[k]==b[k],(k,a['mode'],a['case'])
    for mode in stats:
        ms = sorted(r['ms'] for r in repeat if r['mode']==mode)
        assert round(median(ms),3) == stats[mode]['median_ms']
        assert round(ms[ceil(.95*len(ms))-1],3) == stats[mode]['p95_ms']
    print('288 repeated trials agree on decisions, payload sizes, proposal fields and token counts.')
    controls = read('results/controls.json')
    end = Counter(controls['outputs_by_repeat'][w][-1] for w in controls['words'])
    assert len(controls['words'])==77 and end['call next_cover']==11 and end['respond propose']==22
    full = more['experiment']['full']
    assert full['original']['input'] == full['swap_explanations']['input'] == 9232
    assert full['original']['tokens'][1] == full['no_hint']['tokens'][1] == 'next_cover'
    assert full['swap_explanations']['tokens'][1] == full['both']['tokens'][1] == 'find_cover'
    assert full['facts']['allowed'] and full['only_hint_and_facts']['allowed']
    s = more['experiment']['sweeps']
    assert next(i for i,r in enumerate(s['later']) if not r['allowed'])==9
    assert next(i for i,r in enumerate(s['later']) if r['tokens'][1]=='next_cover')==11
    assert s['later'][13]['confidence']>.8 and not s['later'][13]['allowed']
    assert all(r['allowed'] for r in s['now']+s['afterward'])
    for w in s:
        for i,r in enumerate(s[w]):
            assert r['input']==54+2*i
            assert ' '.join(r['tokens'][:-1])==controls['outputs_by_repeat'][w][i]
    routing, recovery = more['routing'],more['recovery']
    trace = validate_traces(routing)
    assert routing['summary']['mixed']['Agent'] == {'match':18,'review':3,'wrong':3}
    assert routing['summary']['mixed']['DeskAgent'] == {'match':18,'review':5,'wrong':1}
    assert all(r == {'match':18,'review':3,'wrong':3}
               for r in routing['summary']['all_after_offer'].values())
    for ctx, results in routing['summary'].items():
        for cls, counts in results.items():
            rows = [x for x in routing['rows'] if x['context']==ctx and x['agent']==cls]
            assert len(rows)==len({r['question'] for r in rows})==24
            assert Counter(r['status'] for r in rows)==counts
            assert all(r['trace'] in trace for r in rows)
            print(ctx,cls,counts)
    validate_traces(recovery)
    assert len(recovery['cases'])==8 and all(x['match'] for x in recovery['cases'])
    print('Eight simulated confirmations verified. Evidence checks passed.')

if __name__=='__main__':
    main()
