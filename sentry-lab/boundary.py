"""Counterfactual Sentry experiment. Fixed prompts only. Cloud delivery is opt-in."""
from agent import Agent,compact
from study import ASK, CASE
from trace_sink import start,finish
from pathlib import Path
import sys,sentry_sdk as sdk
class Boundary(Agent):
    def __init__(self,n,term):
        super().__init__(CASE,'focused')
        self.n=n
        self.term=term
    def attrs(self,op):
        return {**super().attrs(op),'qr.experiment':'boundary','qr.term':self.term,'qr.copies':self.n}
    def execute(self,tool):
        f,body,hit=super().execute(tool)
        new=body+(' minutes '+self.term)*self.n
        with sdk.start_span(name='inject synthetic note',attributes={'sentry.op':'function','qr.term':self.term,
            'qr.copies':self.n,'qr.fact_bytes':len(body.encode()),'qr.model_bytes':len(new.encode())}):
            return f,new,hit
    def model(self,prompt,phase,summary):
        out=super().model(prompt,phase,summary)
        if phase=='render':
            self.score=float(out['confidence'])
            action=' '.join(out['tokens'][:-1])
            expected='respond propose'
            sdk.get_current_span().set_attributes({'qr.expected_action':expected,'qr.actual_action':action,
              'qr.confident_mismatch':action!=expected and self.score>=.8,'qr.render_score':self.score})
        return out
def run(path,cloud):
    if path.exists():raise FileExistsError(path)
    sink=start(cloud)
    rows=[]
    for n in (0,8,9,10,11,12,13,49):
        for term in (['later','now'] if n else ['later']):
            a=Boundary(n,term)
            r=a.ask(ASK)
            r.update(copies=n,term=term,score=a.score)
            rows.append(r)
    data=finish(sink,rows,path)
    for r in rows:
        ss=[s for s in data['spans'] if s['trace']==r['trace']]
        assert len(ss)==6
        assert sum(s['attributes'].get('gen_ai.usage.input_tokens',0) for s in ss)==r['input']
        tools=[s for s in ss if s['attributes']['sentry.op']=='gen_ai.execute_tool']
        assert len(tools)==1 and tools[0]['attributes']['gen_ai.tool.name']=='find_cover'
        print(r['copies'],r['term'],r['input'],round(r['score'],4),r['decisions'][-1],r['trace'][:10])
if __name__=='__main__':run(Path(sys.argv[1]),'--send' in sys.argv)
