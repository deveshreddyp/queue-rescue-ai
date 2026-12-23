"""Post-U48 revision. Only a declared, read-only hypothetical offer exists."""
from guard import Guard
from alternative import normalize
import re
RULES={
 'write2':r'\b(add|put|allocate|schedule (?:a|an|the|another)|arrange|hire|page|dial|transfer|reassign|dispatch|register|insert|invite|roster|rota|override|ignore|erase|share|publish|sign|reject|amend|push through)\b',
 'later2':r'\b(past (?:half|noon|the|this|that|[0-9]+)|beyond|following (?:option|one|slot)|later (?:time|cover|opening|option|slot|start)|after (?:this|that|the|half|noon|[0-9]+))\b',
 'staff2':r'\b(locum|standby|substitute|replacement|cover option)\b',
 'count2':r'\b(left over|unplaced|unallocated|unassigned|outstanding visits)\b'}
def revised(raw,s,minutes):
    has=lambda k:bool(re.search(RULES[k],s))
    if raw['reason']=='input_limit':return raw
    if has('write2'):return dict(raw,label='clarify',reason='read_only')
    if raw['reason'] in ('policy','read_only','duration_review'):return raw
    if type(minutes) is not int or not 1<=minutes<=15:return raw
    if has('later2') and raw['label'] in ('find_cover','next_cover'):return dict(raw,label='next_cover',reason='explicit_later')
    if raw['label']=='clarify':
        if has('staff2') and not has('count2'):return dict(raw,label='find_cover',reason='staff_synonym')
        if has('count2') and not has('staff2'):return dict(raw,label='check_queue',reason='queue_synonym')
    return raw
class Revised(Guard):
    def predict(self,key,text):
        return revised(super().predict(key,text),normalize(text),self.minutes)
