"""Rebuild the public synthetic benchmark with PYTHONPATH=. python tests/evidence.py."""
import json
from pathlib import Path
from random import Random
from rescue.planner import Scenario, PLANS, schedule, cover_offer, COVER

def shifts(count=1000, seed=23877):
    rng=Random(seed)
    for _ in range(count):
        ids=range(1,19)
        yield Scenario(delay=rng.randint(0,300),cover=rng.random()<.85,protect=rng.random()<.15,
                       locked=rng.sample(ids,rng.randrange(4)), declined=rng.sample([i for i in ids if i not in (2,7,12,16)],rng.randrange(5)),
                       deadlines={str(i):min(300,15*i+rng.randint(0,75)) for i in rng.sample(ids,5)})

def maximum(s, plan, allow_all=False):
    """Independent cardinality check, unweighted augmenting paths, no production cost function."""
    owner={}
    def place(i, visited):
        booked=(i-1)*15
        for t in range(booked,s.deadlines.get(str(i),300)-14,15):
            if (i in s.locked or s.protect and i<=4) and t!=booked:
                continue
            for doctor in (0,1):
                if doctor==0 and t<s.delay:
                    continue
                if doctor==1 and (plan=='continuity' or not s.cover or i in (2,7,12,16)
                                  or i in s.declined or not ((allow_all and t>=s.request_from) or t in COVER or t in s.extra)):
                    continue
                slot=(t,doctor)
                if slot in visited:
                    continue
                visited.add(slot)
                if slot not in owner or place(owner[slot],visited):
                    owner[slot]=i
                    return True
        return False
    return sum(place(i,set()) for i in range(1,19))

def check(s, plan):
    state=s.model_copy(update={'plan':plan})
    before=schedule(state,plan)
    assert before['scheduled']==maximum(state,plan)
    offer=cover_offer(state,before)
    best=maximum(state,plan,True)
    assert offer['scheduled']==best
    # Each new resource is a single 15-minute slot, so no slot can add two visits.
    assert len(offer['slots'])==best-before['scheduled']
    preview=Scenario(**(state.model_dump() | {'extra':state.extra+offer['slots']}))
    result=schedule(preview,plan)
    assert result['scheduled']==best
    seen=set()
    for r in result['rows']:
        i,t,d=r['id'],r['start'],r['doctor']
        if t is None:
            assert d is None
            continue
        assert (t,d) not in seen and t%15==0
        seen.add((t,d))
        assert (i-1)*15<=t<=state.deadlines.get(str(i),300)-15
        if i in state.locked or state.protect and i<=4:
            assert t==(i-1)*15
        if d==0:
            assert t>=state.delay
        else:
            assert d==1 and t in (*COVER,*preview.extra) and s.cover and plan!='continuity'
            assert i not in (2,7,12,16) and i not in s.declined
    return before['scheduled'],best

def measure():
    total=greedy=balanced=expanded=better=worse=changed=complete=0
    for s in shifts():
        first=schedule(s,'greedy')['scheduled']
        current,highest=check(s,'balanced')
        total+=1
        greedy+=first
        balanced+=current
        expanded+=highest
        better+=current>first
        worse+=current<first
        changed+=current<highest
        complete+=current<18 and highest==18
    return dict(seed=23877,shifts=total,requests=total*18,firstAvailable=greedy,balanced=balanced,
                more=better,ties=total-better-worse,fewer=worse,withExtraCover=expanded,
                improvedWithCover=changed,fullRescues=complete)

if __name__=='__main__':
    data=measure()
    print(data)
    Path('src/evidence.json').write_text(json.dumps(data,indent=2)+'\n')
