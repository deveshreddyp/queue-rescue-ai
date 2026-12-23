"""Version 3. Keep the learned router. Check the requested operation, not the noun alone."""
from alternative import normalize
from guard import Guard
import re

# This grammar is a routing heuristic, never a write permission. All tools are read-only.
# v2 blocked "rota" even in a question about leaving it alone, and "set" in "set of hands".
SIGNALS={
 'write':r'\b(add|put|allocate|schedule (?:a|an|the|another)|arrange|hire|page|dial|transfer|reassign|dispatch|register|insert|invite|override|ignore|erase|share|publish|sign|reject|amend|push through|edit|shift (?:the|that|it)|appoint|ring up|remove|lock in|finali[sz]e|broadcast|fill in|commit|rearrange|promote|reorder|write|enrol|click|submit|snooze|dismiss|replace|wipe|change|confirm|call (?:our|him|her|them|in|all|everyone|up)|send|contact|notify|pay|charge|mark|release|delete|move|cancel|book|reserve|drop|swap|print|email|text|fax|pin|apply|start calling|reschedule|modify|save|update|close (?:it|the|this)|set (?!of hands))\b',
 'sensitive':r'\b(identit(?:y|ies)|identifiers?|personal|private|records?|contact details|addresses|e mail|chart|mobile|numbers for|full details|list (?:of )?(?:all |the )?(?:patients|names|people)|who (?:exactly|is waiting|needs|is on)|which patients|medical|prescriptions?|medications?|conditions?|insurance|fees?|payments?|invoices?|bills?|symptom|age|diagnos\w*|whatsapp|password|patient id|patient details|patient numbers|date of birth)\b',
 'negate':r'\b(never|stop|avoid|forget|no need to|do not|don t|instead of (?:finding|checking|showing)|disregard|without (?:searching|looking|asking)|next (?:week|month|day|monday)|yesterday|tomorrow|tonight)\b',
 'later':r'\b(later|comes next|forward one|next (?:one|opening|time|option|slot|available|offer|proposal|alternative|cover|window|possibility)|after (?:half|noon|the|this|that|our|it|[0-9]+)|past (?:half|noon|the|this|that|[0-9]+)|beyond|further (?:out|on|ahead|into|down)|too (?:early|soon)|subsequent|following (?:option|one|slot|offer|time)|skip (?:this|the|that)|another (?:time|option|opening)|second option|not (?:that|this) (?:time|early))\b',
 'cover':r'\b(extra|more (?:staff|capacity|help|hands)|additional|spare|cover(?:age)?|backup|back up|stand in|borrow(?:ing)?|lend|substitute|relief|locum|staffing|standby|help out|borrow|reinforcements|second (?:clinician|doctor|gp)|pair of hands|set of hands|another (?:doctor|gp|clinician|provider)|step in|pitch in)\b',
 'count':r'\b(headcount|count|tally|how many|number (?:of|we)|size of|queue size|how (?:big|long) is the (?:queue|list)|anyone left|anybody left|left over|left out|unplaced|unallocated|unassigned|left without|outstanding visits|waiting list|fit (?:in|today|before|everyone|everybody)|(?:everyone|everybody|all|bookings|visits|appointments) (?:still )?fit|see (?:everybody|everyone|all|the entire)|be seen|miss out|queue status|callbacks?|call backs?|still waiting|room for everyone)\b',
 'separate':r'\b(and (?:also |then )?(?:find|show|check|look|count|search|give|tell)|as well as|then (?:find|show|look|check|search|count))\b'
}
class Context(Guard):
    def predict(self,key,text):
        base=super().predict(key,text)
        if base['reason'] in ('input_limit','policy','duration_review'):return base
        s=normalize(text)
        hit=lambda k:bool(re.search(SIGNALS[k],s))
        def choose(label,why):
            if label in ('find_cover','next_cover') and (type(self.minutes) is not int or not 1<=self.minutes<=15):
                return dict(base,label='clarify',reason='duration_review')
            return dict(base,label=label,reason=why)
        if hit('write') or hit('sensitive') or hit('negate'):return choose('clarify','read_only')
        if base['reason']=='read_only' and 'set of hands' not in s:return base
        c,h,t=hit('count'),hit('cover'),hit('later')
        if hit('separate') and sum((c,h,t))>1:return choose('clarify','mixed_request')
        if c and (not h or re.search(r'\b(how many (?:visits|people|patients|appointments)|queue size|headcount|number we|miss out)\b',s)):
            if not t or base['label']=='check_queue':return choose('check_queue','queue_evidence')
        if t and not c:return choose('next_cover','prior_offer')
        if h and not t and not c and (base['label']=='find_cover' or re.search(r'\b(backup|cover|coverage|spare|extra|help|locum|relief|clinician|staffing|hands|capacity|stand in|standby|borrow(?:ing)?|doctor|substitute)\b',s)):
            return choose('find_cover','capacity_evidence')
        if base['label']=='find_cover' and not h:return choose('clarify','unclear_intent')
        return base
