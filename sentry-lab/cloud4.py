"""Replay four published examples. Offline by default. Run --audit to check the saved evidence."""
import argparse
import gzip
import json
from hashlib import sha256
from pathlib import Path

import sentry_sdk as sdk
from round4 import Round, Revised, V4, variants, getdata, query, HERE, start, finish

IDS = ('R060','R020','R106','R143')
DIGEST = '3820d51936721752010ffa50bcffb0b33af9cf7eea50d3a52bb25bd204ae7ec9'

class Replay(Round):
    def model(self, prompt, phase, summary):
        decision = super().model(prompt, phase, summary)
        # The expected label only annotates the trace after inference.
        choice = self.detail['label']
        sdk.get_current_span().set_attributes({
            'qr.expected': self.expected, 'qr.choice': choice,
            'qr.wrong_call': choice not in ('clarify', self.expected),
            'qr.outcome': 'correct' if choice == self.expected else
                          ('deferred' if choice == 'clarify' else 'wrong')
        })
        return decision

def replay(path, send, cases):
    if path.exists():
        raise FileExistsError(path)
    old = Revised()
    models = dict(joined=old, base=old, candidate=V4())
    sink = start(send)
    rows = []
    for key in IDS:
        x = cases[key]
        for k in variants:
            desk = Replay(models[k], key)
            desk.release, desk.cohort, desk.expected = k, 'replay-r4', x['label']
            row = desk.ask(query(x, k))
            row.update(release=k)
            rows.append(row)
    finish(sink, rows, path)

def export(path):
    """Export just the public replay fields and HTTP acknowledgements."""
    with gzip.open(path) as f:
        data = json.load(f)
    status = {i:b['status'] for b in data['receipts'] for i in b['span_ids']}
    assert status and set(status.values()) == {200}
    view = {}
    for r in data['rows']:
        ss = [s for s in data['spans'] if s['trace']==r['trace']]
        [a] = [s for s in ss if s['attributes']['sentry.op']=='gen_ai.invoke_agent']
        assert all(status[s['id']]==200 for s in ss)
        view.setdefault(r['case'],{})[r['release']] = {
            'id':r['trace'], 'call':r['tool'], 'reply':r['reply'],
            'spans':len(ss), 'ms':a['ms'], 'http':status[a['id']]
        }
    out = HERE.parent/'public/sentry/replays.js'
    out.write_text('const replays='+json.dumps(view,separators=(',',':'))+';\n')

def check(path, cases):
    with gzip.open(HERE/'results/round4.json.gz') as f:
        original = {(r['case'],r['release']):r for r in json.load(f)['rows']}
    with gzip.open(path) as f:
        saved = json.load(f)
    rows, spans = saved['rows'], saved['spans']
    assert len(rows) == len(IDS)*len(variants) == len({r['trace'] for r in rows})
    assert {(r['case'],r['release']) for r in rows} == {(i,k) for i in IDS for k in variants}
    assert {s['trace'] for s in spans} == {r['trace'] for r in rows}
    if saved['receipts']:
        assert all(200 <= b['status'] < 300 for b in saved['receipts'])
        assert sorted(s['id'] for s in spans) == sorted(i for b in saved['receipts'] for i in b['span_ids'])
    for r in rows:
        i, k = r['case'], r['release']
        old = original[i,k]
        assert all(old[t] == r[t] for t in ('tool','facts','reply'))
        def find(op):
            return [s for s in spans if s['trace']==r['trace'] and s['attributes']['sentry.op']==op]
        [agent] = find('gen_ai.invoke_agent')
        [model] = find('ml.classify')
        calls = find('gen_ai.execute_tool')
        assert [s['attributes']['gen_ai.tool.name'] for s in calls] == ([r['tool']] if r['tool'] else [])
        assert all(s['parent']==agent['id'] for s in [model]+calls)
        assert json.loads(model['attributes']['gen_ai.input.messages'])[0]['parts'][0]['content']==query(cases[i],k)
        a = agent['attributes']
        assert a['qr.case_id']==i and a['qr.release']==k and a['qr.expected']==cases[i]['label']
        assert a['qr.choice']==(r['tool'] or 'clarify')
        assert a['qr.wrong_call']==(r['tool'] is not None and r['tool']!=cases[i]['label'])
        print(i,k,a['qr.choice'],a['qr.outcome'],r['trace'][:12])
    print(len(spans),'spans verified.',len(saved['receipts']),'ingestion acknowledgements.')

if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('path', type=Path)
    cli.add_argument('--export', action='store_true')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--audit',action='store_true')
    mode.add_argument('--send',action='store_true')
    args = cli.parse_args()
    assert sha256((HERE/'independent.json').read_bytes()).hexdigest()==DIGEST
    cases = {r['id']:r for r in getdata() if not r['duplicate']}
    if not args.audit:
        replay(args.path, args.send, cases)
    check(args.path, cases)
    if args.export:
        export(args.path)
