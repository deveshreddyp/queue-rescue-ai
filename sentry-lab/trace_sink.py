"""Keep a local allowlist of spans. For opted-in runs count SDK HTTP receipts, too."""
import os
import json
import gzip
from pathlib import Path
import sentry_sdk as sdk
from telemetry import Tee, setup, extract

class Receipts(Tee):
    def __init__(self,options):
        self.batches=[]
        super().__init__(options)

    # Hook for the pinned sentry-sdk 3.1.0 only. Never store request headers or DSNs.
    def _handle_response(self,response,envelope):
        if envelope:
            items=[s['span_id'] for i in envelope.items if i.type=='span'
                   for s in json.loads(i.get_bytes())['items']]
            self.batches.append({'status':response.status, 'span_ids':items})
        super()._handle_response(response,envelope)

def start(send=False):
    if not send:
        return setup(False)
    import re
    dsn=os.environ.get('SENTRY_DSN','')
    if not re.fullmatch(r'https://[a-zA-Z0-9]+@o\d+\.ingest(?:\.[a-z0-9-]+)?\.sentry\.io/\d+',dsn):
        raise ValueError('Supply a Sentry Cloud public project DSN in SENTRY_DSN')
    sdk.init(dsn=dsn,transport=Receipts,server_name='queue-lab', release='queue-audit@2.0',
             environment='simulation',traces_sample_rate=1.0,default_integrations=False,
             auto_enabling_integrations=False,max_breadcrumbs=0)
    return sdk.get_client().transport

def finish(sink,rows,path):
    sdk.flush(timeout=90)
    spans=extract(sink)
    batches=getattr(sink,'batches',[])
    if isinstance(sink,Receipts):
        assert batches and all(200<=b['status']<300 for b in batches), 'Missing HTTP receipt'
        assert sorted(s['id'] for s in spans)==sorted(i for b in batches for i in b['span_ids'])
    assert len(rows)==len({r['trace'] for r in rows})
    assert {r['trace'] for r in rows}=={s['trace'] for s in spans}
    for r in rows:
        own=[s for s in spans if s['trace']==r['trace']]
        r['ms']=next(s['ms'] for s in own if s['attributes']['sentry.op']=='gen_ai.invoke_agent')
    result=dict(rows=rows,spans=spans,receipts=batches)
    with gzip.open(path,'xt',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,separators=(',',':'))
    print(path,len(rows),'traces,',len(spans),'spans,',len(batches),'HTTP receipts',flush=True)
    return result
