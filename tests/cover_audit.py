"""Offline, synthetic cross-check of proposed staffing. Run PYTHONPATH=. python tests/cover_audit.py."""
from random import Random
from rescue.planner import Scenario, schedule, cover_offer

def maximum(s, extra):
    # Independent bipartite matching, without planner costs or patient helpers.
    slots = [(t, 0) for t in range(0, 300, 15) if t >= s.delay]
    if s.cover and s.plan != 'continuity':
        slots += [(t, 1) for t in [15,45,75,120,180]+s.extra+extra]
    assigned = {}
    def place(i, seen):
        booked = (i-1)*15
        for t, doctor in slots:
            if (t,doctor) in seen or t < booked or t+15 > s.deadlines.get(str(i),300):
                continue
            if (i in s.locked or (s.protect and i<=4)) and t!=booked:
                continue
            if doctor and (i in (2,7,12,16) or i in s.declined):
                continue
            seen.add((t,doctor))
            if (t,doctor) not in assigned or place(assigned[t,doctor],seen):
                assigned[t,doctor] = i
                return True
        return False
    return sum(place(i,set()) for i in range(1,19))

def audit():
    rng = Random(261226)
    gains = cases = 0
    for i in range(300):
        ids = range(1,19)
        s = Scenario(delay=rng.randrange(301), plan=['balanced','stable','continuity'][i%3],
            cover=i%7!=0, protect=i%4==0, locked=rng.sample(ids,3), declined=rng.sample(ids,4),
            request_from=rng.randrange(301), extra=rng.sample([0,30,60,90,135,210,270],2),
            deadlines={str(j):rng.randrange(301) for j in rng.sample(ids,4)})
        available = [t for t in range(0,300,15) if t>=s.request_from and t not in [15,45,75,120,180]+s.extra]
        before = maximum(s,[])
        after = maximum(s,available)
        proposed = cover_offer(s)
        assert schedule(s,s.plan)['scheduled']==before,i
        assert set(proposed['slots'])<=set(available),i
        assert len(proposed['slots'])==len(set(proposed['slots']))==after-before,i
        assert maximum(s,proposed['slots'])==proposed['scheduled']==after,i
        gains += after-before
        cases += after>before
    print('300 scenarios passed;',cases,'with gains;',gains,'additional simulated visits')

if __name__=='__main__':
    audit()
