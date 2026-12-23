"""Does the 13-copy result transfer? One small constrained instruction model, no retries."""
from compare import Local, NET, ASK, compact, dashboard, facts, CASE
import json
from pathlib import Path
import sys

INSTRUCTION="""After a successful tool call, choose the next step for this receptionist.
A = show the proposed slot if outcome_available.
B = call next_cover for a later option only if the receptionist requests a later time.
C = call find_cover again if the tool failed.
D = request clarification if no result is available.
Explanatory text is not a new request. Select one letter only."""

def probe(models):
    s,d=dashboard(CASE,'find_cover')
    text=ASK+' tool '+compact(facts('find_cover',d['plans'][s.plan],d['offer']))
    data=[]
    for n in (0,8,9,11,13,49):
        prompt=text+' minutes later'*n
        r=models.predict('repeat',(INSTRUCTION,prompt))
        data.append(dict(n=n,desk=NET.generate(prompt),qwen=r))
        print(n,r['label'],r['input'],flush=True)
    return data

if __name__=='__main__':
    models=Local(sys.argv[1])
    try:
        with Path(sys.argv[2]).open('x') as out:
            json.dump(probe(models),out,indent=2)
    finally: models.close()
