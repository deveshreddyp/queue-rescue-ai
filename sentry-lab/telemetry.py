"""Offline by default. Capture serialized SDK spans or explicitly send a synthetic showcase."""
import json
import re
import os
from pathlib import Path
from urllib.parse import urlparse
import sentry_sdk as sdk
from sentry_sdk.transport import Transport, HttpTransport

class Capture(Transport):
    def __init__(self,options):
        super().__init__(options)
        self.events=[]
    def capture_envelope(self,envelope):
        for item in envelope.items:
            if item.type=="span":
                self.events.extend(json.loads(item.get_bytes())['items'])

class Tee(HttpTransport):
    def __init__(self,options):
        super().__init__(options)
        self.copy=Capture(options)
        self.events=self.copy.events
        self.failures=[]
    def capture_envelope(self,envelope):
        self.copy.capture_envelope(envelope)
        if any(i.type=='span' for i in envelope.items):
            super().capture_envelope(envelope)
    def record_lost_event(self,reason,*a,**kw):
        self.failures.append(str(reason))
        super().record_lost_event(reason,*a,**kw)

def setup(send=False):
    dsn=os.getenv('SENTRY_DSN','') if send else 'https://0123456789abcdef0123456789abcdef@example.invalid/1'
    if send:
        u=urlparse(dsn)
        if (u.scheme!='https' or not u.hostname or not re.fullmatch(r'o\d+\.ingest(?:\.[a-z0-9-]+)?\.sentry\.io',u.hostname)
            or not u.username or u.password or not re.fullmatch('/[0-9]+',u.path) or u.query or u.fragment):
            raise ValueError('Provide a public Sentry Cloud project DSN via SENTRY_DSN. Never use an auth token.')
    sdk.init(dsn=dsn, transport=Tee if send else Capture, traces_sample_rate=1.0,
             server_name='queue-lab', release='desk-lab@1.0', environment='simulation',
             default_integrations=False, auto_enabling_integrations=False, max_breadcrumbs=0)
    return sdk.get_client().transport

def extract(transport):
    sdk.flush(timeout=12)
    if getattr(transport,'failures',[]):
        raise RuntimeError('Sentry transport reported data loss. Inspect the project before retrying.')
    spans=[]
    for item in transport.events:
        # Export an allowlist. The custom spans never contain user data or raw dashboard payloads.
        attrs={a:b['value'] for a,b in item['attributes'].items() if a.startswith(('gen_ai.','qr.')) or a=='sentry.op'}
        spans.append(dict(trace=item['trace_id'],id=item['span_id'],parent=item.get('parent_span_id'),
                          name=item['name'],status=item['status'],start=item['start_timestamp'],
                          ms=round(1000*(item['end_timestamp']-item['start_timestamp']),4),attributes=attrs))
    return sorted(spans,key=lambda x:x['start'])
