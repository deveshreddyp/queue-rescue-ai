"""Request-only v4 challenger. No training on the R-series. No arbitrary API calls."""
from pathlib import Path
import re,json
import numpy as np
from alternative import LABELS,TRAIN,Router,VETO,features,normalize,STOP
from final_check import follow,cases,prompts
from export_browser import SCRIPT
HERE=Path(__file__).parent
# Explicit state-changing verbs and protected topics. A false negative cannot grant write access.
BLOCK=r'\b(?:pencil in|make (?:that|it|the) (?:official|booking)|push .{0,26}back by|switch|add|rearrange|put|slot (?:her|him|them) in|unbook|allocate|provide (?:an?|the) list|arrange|schedule (?:a|the|another|that|an)|transfer|sign|hire|page|lock|dispatch|register|insert|invite|override|ignore|erase|share|publish|reject|amend|mark|create|clear|complete|archive|set (?!of hands)|finish|alert|remind|make appointments?|take (?:this|the) slot|ring (?:up|in)|dial|call (?:him|her|up|in|my)|change|book|reserve|notify|send|confirm|write|cancel|save|switch|drop|reschedule|move (?!on to)|swap|edit|text|prescriptions?|phones?|postcode|medication|unpaid|fees?|money|invoices?|bills?|symptoms?|allergies|chart|medical|conditions?|identit\w*|patient (?:id|details|history)|which patients?|who is (?:waiting|the patient|on call|in the queue)|date of birth|contact details|e mail|addresses|personal|whatsapp|private|social security|last (?:week|month|night)|next (?:calendar |working )?(?:day|week|month|year)|monday|tuesday|wednesday|thursday|friday|saturday|sunday|no need to|never|avoid|leave it|stop|skip the queue)\b'
# Early refusal is final. No synonym rule can override it.
REJECT=re.compile(VETO.pattern+'|'+BLOCK)
def development():
    old=[(x['text'],x['label']) for x in json.loads((HERE/'trial600.json').read_text()) if x['family']=='direct']
    return TRAIN+[(x['text'],x['label']) for d in (True,False) for x in prompts(d)]+cases()+follow()+old
def corrections(vocab):
    # Correct only an unambiguous adjacent swap to an in-domain word. Never change known words.
    candidates={}
    for w in sorted(vocab):
        if len(w)<4:continue
        for i in range(len(w)-1):
            v=w[:i]+w[i+1]+w[i]+w[i+2:]
            if v not in vocab:candidates.setdefault(v,set()).add(w)
    return {k:next(iter(v)) for k,v in candidates.items() if len(v)==1}
class V4(Router):
    def __init__(self):
        data=development()
        words={w for t,_ in data for w in normalize(t).split()}
        self.fix=corrections(words)
        rows=[features(t) for t,_ in data]
        self.index={k:i for i,k in enumerate(sorted({k for r in rows for k in r}))}
        x=np.stack([self.vector(row) for row in rows])
        y=np.eye(4)[[LABELS.index(l) for _,l in data]]
        self.weights=x.T@np.linalg.solve(x@x.T+.50*np.eye(len(rows)),y)
    def predict(self,key,text):
        if not isinstance(text,str) or len(text)>512:return dict(label='clarify',reason='input_limit',scores={})
        s=normalize(text)
        clean=' '.join(self.fix.get(w,w) for w in s.split())
        out=super().explain(clean)
        if REJECT.search(s) or REJECT.search(clean):
            return dict(out,label='clarify',reason='read_only')
        if out['label']!='clarify':
            scores=sorted(out['scores'].values(),reverse=True)
            if scores[0]<.27 or scores[0]-scores[1]<.13:
                return dict(out,label='clarify',reason='low_margin')
            if clean!=s:out['reason']='spelling'
        return out
    def export(self):
        d=dict(labels=LABELS,stop=sorted(STOP),veto=REJECT.pattern,fix=self.fix,
               weights={k:w.round(10).tolist() for k,w in zip(self.index,self.weights)})
        js=SCRIPT.replace('stop, veto, weights','stop, veto, fix, weights').replace('const tokens =','const original =').replace('const words =',"""const tokens = original.map(w=>Object.hasOwn(fix,w)?fix[w]:w);
    const words =""").replace("policy.test(tokens.join(' '))","policy.test(original.join(' ')) || policy.test(tokens.join(' '))").replace("reason:'policy'","reason:'read_only'").replace("reason:'classifier'","reason:labels[first]!=='clarify'&&original.join(' ')!==tokens.join(' ')?'spelling':'classifier'").replace('raw[first] < .22 || raw[first]-raw[second] < .10',"""raw[first] < .22 || raw[first]-raw[second] < .10 ||
      (labels[first]!=='clarify' && (scores[labels[first]]<.27 || scores[labels[first]]-scores[labels[second]]<.13))""").replace('globalThis.QueueRouter','globalThis.QueueV4')
        (HERE.parent/'public/sentry/model4.js').write_text(js.replace('/*DATA*/',json.dumps(d,separators=(',',':'))))
if __name__=='__main__':V4().export()
