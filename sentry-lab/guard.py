"""Post-evaluation guard. Validate routing evidence and duration before dispatch."""
import json,re
from pathlib import Path
from alternative import Router,normalize
from bounds import fit
from field_reply import FieldDesk
from compare import prompts
from trace_sink import start,finish
PATTERNS={
'write':r'\b(mark|close|complete|archive|clear|remove|set|save|change|update|delete|finish|send|notify|cancel|book|confirm|move|reschedule)\b',
'find_cover':r'\b(cover|backup|back up|staff|staffing|doctor|clinician|help|extra|spare|capacity|relief|borrow|borrowing|hands|reinforcements)\b',
'next_cover':r'\b(next|later|after|past|ahead|beyond|back|further|forward|early|soon)\b',
'check_queue':r'\b(queue|visits?|slots?|wait|waiting|callbacks?|call back|fit|count|number|headcount|seen|see|schedule|appointments?|backlog|many|bookings?)\b'}
class Guard:
    def __init__(self,minutes=15):
        self.model=Router()
        self.minutes=minutes
    def predict(self,key,text):
        raw=self.model.explain(text)
        label=raw['label']
        s=normalize(text)
        if label=='clarify': return raw
        if re.search(PATTERNS['write'],s): reason='read_only'
        elif not re.search(PATTERNS[label],s): reason='unclear_intent'
        elif label!='check_queue' and fit(self.minutes,15)!='within': reason='duration_review'
        else: return raw
        return dict(raw,label='clarify',reason=reason)

def evaluate(out):
    sink=start()
    router=Guard()
    rows=[]
    for c in prompts(False):
        desk=FieldDesk(router,c['id'])
        r=desk.ask(c['text'])
        r.update(expected=c['label'],reason=desk.detail['reason'])
        rows.append(r)
    finish(sink,rows,out)
    print('matched',sum((r['tool'] or 'clarify')==r['expected'] for r in rows),
          'wrong calls',sum(bool(r['tool']) and r['tool']!=r['expected'] for r in rows),
          'misses',[r['case'] for r in rows if (r['tool'] or 'clarify')!=r['expected']])
    for duration in (None,0,15,16,30):
        g=Guard(duration)
        assert g.predict('ridge','Do we have any callbacks?')['label']=='check_queue'
        for text in ('Find extra cover','Try later'):
            assert (g.predict('ridge',text)['label']=='clarify')==(duration!=15)

if __name__=='__main__':
    import sys
    evaluate(Path(sys.argv[1]))
