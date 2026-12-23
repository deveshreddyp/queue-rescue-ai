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
from safer import RULES
js+= 'const rules2='+json.dumps(RULES)+';\n'+r"""
function revisedChoice(text,minutes){
 const d=safeChoice(text,minutes),s=(text.normalize('NFKC').toLowerCase().match(/[a-z0-9]+/g)||[]).join(' ');
 const m=k=>new RegExp(rules2[k]).test(s), result=(label,reason)=>({...d,label,reason});
 if(d.reason==='input_limit')return d;
 if(m('write2'))return result('clarify','read_only');
 if(['policy','read_only','duration_review'].includes(d.reason)||!Number.isInteger(minutes)||minutes<1||minutes>15)return d;
 if(m('later2')&&['find_cover','next_cover'].includes(d.label))return result('next_cover','explicit_later');
 if(d.label==='clarify'){
   if(m('staff2')&&!m('count2'))return result('find_cover','staff_synonym');
   if(m('count2')&&!m('staff2'))return result('check_queue','queue_synonym');
 }
 return d;
}
"""
(here.parent/'public/sentry/guard.js').write_text(js)
