"""Four routing policies, one planner, one renderer. Only frozen synthetic prompts."""
import argparse
import sys
import json
import subprocess
import os
from hashlib import sha256
from pathlib import Path
from random import Random
from collections import Counter
import sentry_sdk as sdk
from alternative import Router, TRAIN, normalize,LABELS
from router import training_rows
from agent import DeskAgent,compact,message,TOOLS,NET,dashboard,facts
from study import CASE,ASK
from trace_sink import start,finish

if not __debug__:
    raise RuntimeError('Run without -O')
HERE=Path(__file__).parent
KEYS=('desk','ridge','mini','qwen')
NAMES=dict(desk='Desk',ridge='Word + character',mini='MiniLM',qwen='Qwen2.5 0.5B')
BLIND='b27ab590868b3e975f410c98a377ee61765b9ad120608a3faa05fa4d1f558e37'

def prompts(dev):
    if dev:
        return [dict(id=f'D{i+1:02}',text=text,label=l)
                for i,(l,text) in enumerate((l,t) for l,qs in json.loads(
                    (HERE/'fresh_prompts.json').read_text()).items() for t in qs)]
    path=HERE/'blind.json'
    assert sha256(path.read_bytes()).hexdigest()==BLIND
    rows=json.loads(path.read_text())
    assert len({normalize(r['text']) for r in rows})==80
    assert Counter(r['label'] for r in rows)=={k:20 for k in LABELS}
    seen={normalize(q) for q,_ in TRAIN+list(training_rows())}
    assert not any(normalize(r['text']) in seen for r in rows)
    return rows

class Local:
    def __init__(self,home):
        # Do not pass even the public Sentry DSN to the offline worker.
        env={k:v for k,v in os.environ.items() if k in [
            'PATH','LANG','PYTHONPATH','PYTHONDONTWRITEBYTECODE','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS']}
        self.p=subprocess.Popen([sys.executable,'-u',str(HERE/'isolated.py'),str(home)],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env)
        if self.p.stdout.readline().strip()!='["mini", "qwen"]':
            raise RuntimeError('Offline model process did not start')
        self.ridge=Router()
    def predict(self,k,text):
        if k=='ridge':
            return self.ridge.explain(text)
        self.p.stdin.write(json.dumps([k,text])+'\n')
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())
    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=20)

class Comparison(DeskAgent):
    def __init__(self,key,models,case,cohort):
        super().__init__(CASE)
        self.models=models
        self.key=key
        self.ident=case
        self.cohort=cohort
        # A common previously displayed 12:30 proposal. No score labels are passed in.
        previous=self.focused('find_cover')[1]
        assert previous['slots']==[30]
        self.shown_for=compact(self.state.model_dump())
        self.conversation='qr2-'+cohort+'-'+case+'-'+key+'-'+self.conversation[-8:]
        self.detail={}
    def attrs(self,op):
        return {**super().attrs(op),'gen_ai.agent.name':'QueueRescue / '+self.key,
                'qr.router':self.key,'qr.case_id':self.ident,'qr.cohort':self.cohort}
    def model(self,prompt,phase,summary):
        if self.key=='desk' or phase=='render':
            out=super().model(prompt,phase,summary)
            if phase=='select':
                self.detail={'tokens':out['tokens'],'confidence':out['confidence'],'reason':'attention'}
            return out
        op={'mini':'embeddings','ridge':'classify','qwen':'chat'}[self.key]
        name={'ridge':'ngram-ridge','mini':'all-MiniLM-L6-v2','qwen':'Qwen2.5-0.5B-Instruct-q4'}[self.key]
        a={**self.attrs(op),'qr.phase':phase,'gen_ai.provider.name':'local','gen_ai.request.model':name,
           'gen_ai.input.messages':message('user',prompt)}
        if op=='classify':
            a['sentry.op']='ml.classify'
        if self.key=='qwen':
            from networks import SYSTEM
            a['gen_ai.system_instructions']=compact([dict(type='text',content=SYSTEM)])
        with sdk.start_span(name=op+' '+name,attributes=a) as span:
            self.detail=r=self.models.predict(self.key,prompt)
            label=r['label']
            span.set_attributes({'gen_ai.response.model':name,'qr.policy':r['reason'],
                'qr.scores':compact(r['scores']),'qr.choice':label})
            if self.key=='qwen':
                span.set_attributes({'gen_ai.output.messages':message('assistant',r['selected']),
                                     'qr.constrained':r['constrained']})
            for key in ('input','output'):
                if key in r:
                    span.set_attribute('gen_ai.usage.'+key+'_tokens',r[key])
        # Convert accepted categorical decisions to the original dispatch interface.
        # These adapter symbols are not generated tokens. Only real token counts are traced.
        tokens=['respond','clarify','eos'] if label=='clarify' else ['call',label,'eos']
        return dict(tokens=tokens,confidence=1.,input=r.get('input',0),output=r.get('output',0))

def one(key,models,case,cohort):
    a=Comparison(key,models,case['id'],cohort)
    row=a.ask(case['text'])
    row.update(key=key,case=case['id'],expected=case['label'],selection=a.detail)
    if row['facts']:
        ref,d=dashboard(CASE,row['tool'])
        assert ref==a.state and row['facts']==facts(row['tool'],d['plans'][ref.plan],d['offer'])
        row['prediction']=row['tool']
    else:
        assert a.state==CASE
        row['prediction']='clarify'
    return row

def run(models,path,dev,send):
    cases=prompts(dev)
    for key in KEYS:
        if key!='desk': models.predict(key,ASK)
    cohort='dev' if dev else 'blind'
    rng=Random(2312)
    sink=start(send)
    rows=[]
    for i,case in enumerate(cases):
        for k in rng.sample(KEYS,len(KEYS)):
            rows.append(one(k,models,case,cohort))
        if (i+1)%10==0:
            print(i+1,'cases complete',flush=True)
            if getattr(sink,'failures',[]): raise RuntimeError('SDK delivery issue')
    finish(sink,rows,path)
    for k in KEYS:
        r=[x for x in rows if x['key']==k]
        print(k,Counter('match' if x['prediction']==x['expected'] else
            ('abstention' if not x['tool'] else 'wrong_tool' if x['tool']!=x['expected'] else 'blocked_correct_tool') for x in r))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('models',type=Path)
    cli.add_argument('outfile',type=Path)
    cli.add_argument('--dev',action='store_true',help='use the earlier 24 development cases')
    cli.add_argument('--send',action='store_true',help='also send synthetic SDK traces to Sentry')
    args=cli.parse_args()
    if args.outfile.exists(): cli.error('Choose a new output file')
    local=Local(args.models)
    try: run(local,args.outfile,args.dev,args.send)
    finally: local.close()
