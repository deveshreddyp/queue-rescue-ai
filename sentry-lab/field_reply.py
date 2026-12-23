"""Post-hoc experiment after inspecting Q09. Run locally with no Sentry Cloud export."""
from compare import Comparison, prompts
from alternative import Router
from agent import describe, dashboard, facts, compact
from study import CASE
from pathlib import Path
from trace_sink import start, finish
import sentry_sdk as sdk
import argparse
import json

class WordRouter:
    def __init__(self): self.model=Router()
    def predict(self,key,text):
        assert key=='ridge'
        return self.model.explain(text)

class FieldDesk(Comparison):
    """Use the same first decision, then validate and format without another model."""
    def __init__(self,router,case):
        super().__init__('ridge',router,case,'field')
    def ask(self,question):
        # For one turn following the synthetic 12:30 offer only.
        if self.turn: raise ValueError('Use a fresh preloaded desk for every experiment')
        self.turn=1
        with sdk.isolation_scope():
            sdk.new_trace()
            with sdk.start_span(name='QueueRescue / verified fields',attributes={'sentry.op':'task'}) as root:
                with sdk.start_span(name='invoke_agent QueueRescue',attributes=self.attrs('invoke_agent')) as a:
                    self.model(question,'select',question)
                    label=self.detail['label']
                    row=dict(trace=root.trace_id,tool=None,case=self.ident,reply='Please clarify.',facts=None)
                    if label!='clarify' and self.can_request(label):
                        result,_,_=self.execute(label)
                        with sdk.start_span(name='verify and format',attributes={'sentry.op':'function'}):
                            s,d=dashboard(CASE,label)
                            target=facts(label,d['plans'][s.plan],d['offer'])
                            if s!=self.state or result!=target: raise ValueError('Mismatch with reference plan')
                            row.update(tool=label,reply=describe(result),facts=result)
                    a.set_attribute('qr.reply',row['reply'])
        return row

def run(outfile):
    sink=start()
    router=WordRouter()
    rows=[]
    for c in prompts(False):
        row=FieldDesk(router,c['id']).ask(c['text'])
        row['expected']=c['label']
        row['match']=(row['tool'] or 'clarify')==c['label']
        rows.append(row)
    finish(sink,rows,outfile)
    print(sum(r['match'] for r in rows),'of 80 correct on reused cases')
    for r in rows:
        if r['case']=='Q09': print('Q09',r['reply'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('outfile',type=Path)
    run(cli.parse_args().outfile)
