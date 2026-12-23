"""python replay_field.py bookings.json (after bookings.py)."""
import json,gzip,sys
from final_check import HERE,cases,follow
from pathlib import Path
def traces(name):
    data=json.load(gzip.open(HERE/'results'/(name+'.json.gz')))
    for row in data['rows']:
        spans=[s for s in data['spans'] if s['trace']==row['trace']]
        calls=[s['attributes']['gen_ai.tool.name'] for s in spans if s['attributes']['sentry.op']=='gen_ai.execute_tool']
        assert calls==([row['tool']] if row['tool'] else [])
        yield row['case'],[row['tool'] or 'clarify',row['reason'],row['trace'],[[s['name'],round(s['ms'],3)] for s in spans[1:]]],row
records={f'{key}{i:02}':dict(q=q,gold=y) for key,tests in [('U',cases()),('F',follow())] for i,(q,y) in enumerate(tests,1)}
for k,v,r in traces('fresh'):
    if r['model']=='ridge':records[k]['original']=v
for k,v,r in traces('final-check'):
    if k in records:records[k][r['policy']]=v
assert all('original' in r and 'revised' in r for r in records.values())
data=json.loads(Path(sys.argv[1]).read_text())
(HERE.parent/'public/sentry/field.js').write_text('const tests='+json.dumps(records,separators=(',',':'))+';\nconst bookings='+json.dumps(data['rows'],separators=(',',':'))+';\n')
