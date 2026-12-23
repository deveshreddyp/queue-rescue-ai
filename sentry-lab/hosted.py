"""Read-only, synthetic calls to the deployed simulator. No voice, patient or booking service."""
from urllib.request import Request, urlopen
from pathlib import Path
from hashlib import sha256
import json
import argparse
import sentry_sdk as sdk
from agent import Agent,compact,dashboard,facts,PHRASES
from study import CASE,ASK
from oracle import validate
from trace_sink import start,finish

URL='https://queue-rescue-ai.vercel.app/api/plan'

class Hosted(Agent):
    def execute(self,tool):
        request=dict(scenario=self.state.model_dump(),command=PHRASES[tool])
        attrs={**self.attrs('execute_tool'),'gen_ai.tool.name':tool,
            'gen_ai.tool.call.arguments':compact(request)}
        with sdk.start_span(name='execute_tool '+tool,attributes=attrs) as span:
            with sdk.start_span(name='POST /api/plan',attributes={'sentry.op':'http.client',
                    'http.request.method':'POST','server.address':'queue-rescue-ai.vercel.app'}) as h:
                req=Request(URL,data=compact(request).encode(),headers={'Content-Type':'application/json'})
                with urlopen(req,timeout=45) as r:
                    assert r.status==200 and r.geturl()==URL
                    self.http_status=r.status
                    wire=r.read(250000)
                    self.digest=sha256(wire).hexdigest()
                    self.size=len(wire)
                h.set_attributes({'http.response.status_code':self.http_status,
                    'qr.body_sha256':self.digest,'http.response.body.size':len(wire)})
            payload=json.loads(wire)
            self.payload=payload
            self.state=type(self.state)(**payload['scenario'])
            result=facts(tool,payload['plans'][self.state.plan],payload['offer'])
            body=compact(dict(**result,dashboard=payload) if self.mode=='dashboard' else result)
            span.set_attributes({'gen_ai.tool.call.result':compact(result),'qr.payload_bytes':len(body.encode()),
                 'qr.minutes_later':body.count('minutes later'),'qr.summary_only':self.mode=='dashboard'})
            return result,body,False

def run(path,send):
    shifts=[CASE.model_copy(update={'delay':x}) for x in [120,60,150,105,135,180]]
    sink=start(send)
    rows=[]
    for i,s in enumerate(shifts):
        expected=dashboard(s,'find_cover')[1]
        for mode in (('dashboard','projected') if i%2==0 else ('projected','dashboard')):
            a=Hosted(s,mode)
            a.conversation='hosted-'+a.conversation
            row=a.ask(ASK)
            assert a.payload==expected
            proof=validate(a.payload)
            row.update(wire_bytes=a.size,wire_sha256=a.digest,delay=s.delay,
                       status=a.http_status,equal=True,witness=proof)
            rows.append(row)
            print(mode,s.delay,row['trace'],row['reply'],flush=True)
        sdk.flush(timeout=30)
        if getattr(sink,'failures',[]):
            raise RuntimeError('Check Sentry transport before proceeding')
    finish(sink,rows,path)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--send',action='store_true',help='also send synthetic SDK traces to Sentry')
    cli.add_argument('outfile',type=Path)
    args=cli.parse_args()
    if args.outfile.exists(): cli.error('Choose a fresh output path')
    run(args.outfile,args.send)
