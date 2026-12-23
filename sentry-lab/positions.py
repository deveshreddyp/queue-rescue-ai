"""Exploratory label-order control suggested by Qwen choosing B even at zero repeats."""
import json
import sys
from pathlib import Path
from compare import Local, ASK, compact, dashboard, facts, CASE
from compare_repeats import INSTRUCTION

def run(worker):
    lead,*lines=INSTRUCTION.splitlines()
    options,last=lines[:4],lines[4]
    assert all(x.startswith(y+' = ') for x,y in zip(options,'ABCD'))
    labels=['propose','next_cover','find_cover','clarify']
    s,d=dashboard(CASE,'find_cover')
    text=ASK+' tool '+compact(facts('find_cover',d['plans'][s.plan],d['offer']))
    out=[]
    for offset in range(4):
        order=options[offset:]+options[:offset]
        names=labels[offset:]+labels[:offset]
        system='\n'.join([lead]+[c+t[1:] for c,t in zip('ABCD',order)]+[last])
        for n in (0,13,49):
            r=worker.predict('repeat',(system,text+' minutes later'*n))
            r['label']=names['ABCD'.index(r['selected'])]
            out.append(dict(n=n,order=names,qwen=r))
            print(n,offset,r['selected'],r['label'],flush=True)
    return out

if __name__=='__main__':
    worker=Local(sys.argv[1])
    try:
        with Path(sys.argv[2]).open('x') as out:
            json.dump(run(worker),out,indent=2)
    finally: worker.close()
