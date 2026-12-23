"""Build the web guard and audit fixture from local regression spans."""
from pathlib import Path
from guard import PATTERNS
import json,gzip
here=Path(__file__).resolve().parent
result=here/'results'
def load(name):return json.load(gzip.open(result/(name+'.json.gz')))
a=load('guard')
old={r['case']:r for r in load('field')['rows']}
assert not a['receipts'] and len(a['rows'])==len(old)==80
cases={}
for r in a['rows']:
    ss=[s for s in a['spans'] if s['trace']==r['trace']]
    tools=[s['attributes']['gen_ai.tool.name'] for s in ss if s['attributes']['sentry.op']=='gen_ai.execute_tool']
    assert tools==([r['tool']] if r['tool'] else [])
    assert r['tool'] in (None,r['expected'])
    assert r['expected']==old[r['case']]['expected']
    cases[r['case']]=dict(action=r['tool'] or 'clarify',reason=r['reason'],trace=r['trace'])
assert sum((r['tool'] or 'clarify')==r['expected'] for r in a['rows'])==73
data=dict(patterns=PATTERNS,cases=cases,nhs=json.loads((result/'duration.json').read_text()))
js='const audit='+json.dumps(data,separators=(',',':'))+';\n'
js+=r"""
function safeChoice(text,minutes){
 const d=QueueRouter.explain(text),label=d.label;
 const clean=(text.normalize('NFKC').toLowerCase().match(/[a-z0-9]+/g)||[]).join(' ');
 const matches=k=>new RegExp(audit.patterns[k]).test(clean);
 if(label==='clarify')return d;
 let reason=matches('write')?'read_only':!matches(label)?'unclear_intent':
   label!=='check_queue'&&(!Number.isInteger(minutes)||minutes<1||minutes>15)?'duration_review':null;
 return reason?{...d,label:'clarify',reason}:d;
}
"""
(here.parent/'public/sentry/guard.js').write_text(js)
