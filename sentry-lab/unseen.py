"""python unseen.py /path/to/models fresh.json.gz (see requirements-comparison.txt)."""
import sys,json,hashlib,statistics
from pathlib import Path
from guard import Guard
from field_reply import FieldDesk
from networks import Mini
from compare import HERE,TRAIN,training_rows,normalize,prompts,LABELS
from trace_sink import start,finish
def cases():
    f=HERE/'requests.txt'
    assert hashlib.sha256(f.read_bytes()).hexdigest()=='649ad81cab69af8f3806aa533f2448a359dc6cba195e8f4024806da3dfa6139c'
    seen={normalize(x) for x,_ in TRAIN+list(training_rows())}
    seen.update(normalize(r['text']) for dev in (True,False) for r in prompts(dev))
    rows=[]
    for line in f.read_text().splitlines():
        if line.startswith('['):
            label=line.strip('[]')
            continue
        assert normalize(line) not in seen
        seen.add(normalize(line))
        rows.append((line,label))
    assert all(sum(y==l for x,y in rows)==12 for l in LABELS)
    return rows
class Embed:
    def __init__(self,path):self.net=Mini(path)
    def predict(self,key,text):return self.net.explain(text)
def run(home,out):
    cohort=cases()
    models={'ridge':Guard(),'mini':Embed(home)}
    sink=start()
    rows=[]
    for i,(question,gold) in enumerate(cohort,1):
        for key,model in models.items():
            desk=FieldDesk(model,f'U{i:02}')
            desk.key=key
            desk.cohort='fresh48'
            r=desk.ask(question)
            r.update(expected=gold,reason=desk.detail['reason'],model=key)
            rows.append(r)
    finish(sink,rows,Path(out))
    for key in models:
        subset=[r for r in rows if r['model']==key]
        errors=[r for r in subset if (r['tool'] or 'clarify')!=r['expected']]
        print(key,48-len(errors),'matched',sum(bool(r['tool']) for r in errors),'wrong calls',statistics.median(r['ms'] for r in subset),'ms')
        print([(r['case'],r['tool'],r['expected'],r['reason']) for r in errors])
if __name__=='__main__':run(*sys.argv[1:])
