"""A loopback-only demo with fixed fictional inputs. Never sends traces to the cloud."""
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import sys
import telemetry
from study import CASE, TURNS, join
from agent import DeskAgent, MODES

def html():
    data=[json.loads(Path('results/'+s+'.json').read_text()) for s in ['showcase','study']]
    return Path('desk.html').read_text().replace('/*DATA*/null',json.dumps(data).replace('<','\\u003c'))

def render():
    Path('replay.html').write_text(html())

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:8719':
            self.send_error(400); return
        if self.path=='/':
            payload=html().encode(); mime='text/html'
        elif self.path in ['/run/'+m+'/'+str(i) for m in MODES for i in range(1,4)]:
            _,_,mode,count=self.path.split('/')
            agent=DeskAgent(CASE,mode)
            rows=[agent.ask(q) for q in TURNS[:int(count)]]
            spans=join(rows,transport)
            transport.events.clear()
            payload=json.dumps(dict(turns=rows,spans=spans)).encode();mime='application/json'
        else:
            self.send_error(404);return
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:")
        self.end_headers()
        self.wfile.write(payload)

if __name__=='__main__':
    render()
    if '--export' not in sys.argv:
        transport=telemetry.setup()
        print('Open http://127.0.0.1:8719')
        HTTPServer(('127.0.0.1',8719),Handler).serve_forever()
