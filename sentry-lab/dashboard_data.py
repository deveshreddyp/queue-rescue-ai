"""Derive public replay data from allowlisted Sentry SDK captures. No account or credentials."""
import gzip,json
from pathlib import Path
from collections import Counter
here=Path(__file__).resolve().parent
d=json.load(gzip.open(here/'results/boundary.json.gz'))
assert all(b['status']==200 for b in d['receipts'])
spans=d['spans']
assert len({s['id'] for s in spans})==len(spans)==90 and len(d['rows'])==15
assert Counter(s['id'] for s in spans)==Counter(i for b in d['receipts'] for i in b['span_ids'])
out=[]
for row in d['rows']:
    group=[s for s in spans if s['trace']==row['trace']]
    root,agent,select,tool,note,render=group
    assert agent['parent']==root['id'] and all(s['parent']==agent['id'] for s in group[2:])
    a=agent['attributes']
    assert a['qr.term']==row['term'] and a['qr.copies']==row['copies']
    assert a['qr.confident_mismatch']==(row['score']>=.8 and row['decisions'][1][0]=='call')
    assert tool['attributes']['gen_ai.tool.name']=='find_cover'
    assert json.loads(tool['attributes']['gen_ai.tool.call.result'])['slots']==[30]
    for k in ('input','output'):
        assert sum(s['attributes'][f'gen_ai.usage.{k}_tokens'] for s in (select,render))==row[k]
    out.append(dict(row,spans=[[s['name'],round((s['start']-agent['start'])*1000,4),s['ms']] for s in group[2:]],flag=a['qr.confident_mismatch']))
assert len({(r['term'],r['copies']) for r in out})==15
assert {(r['term'],r['copies']) for r in out if r['flag']}=={('later',13),('later',49)}
(here.parent/'public/sentry/boundary.js').write_text('const boundary='+json.dumps(out,separators=(',',':'))+';\n')
print('15 runs / 90 acknowledged spans / 2 wrong actions over threshold')
