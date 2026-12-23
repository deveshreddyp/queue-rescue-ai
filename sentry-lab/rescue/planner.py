"""Deterministic scheduling for a simulated afternoon clinic. Minutes since noon."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

NAMES = "Ananya Rao,Arjun Nair,Meera Shah,Rohan Das,Kavya Rao,Aditya Jain,Siya Patel,Dev Kumar,Nila Joseph,Vikram Sen,Tara Iyer,Nikhil Rao,Sara Das,Kiran Shah,Anil Nair,Sana Roy,Asha Singh,Om Joshi".split(",")
CLOSE = 300
COVER = (15, 45, 75, 120, 180)
DURATION = 15
PLANS = ("balanced", "continuity", "stable")
LANGS = ("en", "kn", "te", "hi")


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    delay: int = Field(default=90, ge=0, le=300)
    plan: Literal["balanced", "continuity", "stable"] = "balanced"
    deadlines: dict[str, int] = Field(default_factory=dict)
    locked: list[int] = Field(default_factory=list)
    cover: bool = True
    protect: bool = False
    # Earliest time to request new capacity. Confirmed slots are unaffected.
    request_from: int = Field(default=0, ge=0, le=300)
    declined: list[int] = Field(default_factory=list, max_length=18)
    extra: list[int] = Field(default_factory=list, max_length=15)

    @field_validator("extra")
    @classmethod
    def valid_extra(cls, value):
        if len(set(value)) != len(value) or any(t not in range(0,CLOSE,DURATION) or t in COVER for t in value):
            raise ValueError("Only unused quarter-hour cover slots are available")
        return sorted(value)

    @field_validator("deadlines")
    @classmethod
    def valid_limits(cls, value):
        if any(k not in {str(i) for i in range(1,19)} or not 0 <= v <= CLOSE for k,v in value.items()):
            raise ValueError("Use patients 1–18 and departure times from noon to 5 PM")
        return value

    @field_validator("locked","declined")
    @classmethod
    def valid_ids(cls, value):
        if len(set(value)) != len(value) or any(i not in range(1,19) for i in value):
            raise ValueError("Unknown or duplicate patient")
        return value


def clock(t):
    if t is None:
        return "Call back"
    return f"{t//60 or 12}:{t%60:02d} PM"


def patients(s):
    return [dict(id=i, name=name, booked=(i-1)*15, arrived=i<=4,
                 lang=LANGS[(i-1)%4], deadline=s.deadlines.get(str(i), CLOSE),
                 fixed=i in s.locked or (i<=4 and s.protect),
                 declined=i in s.declined, transfer=i not in (2,7,12,16) and i not in s.declined)
            for i,name in enumerate(NAMES,1)]


def assign(costs):
    """Rectangular Hungarian method. Extra columns represent individual callbacks."""
    n,m = len(costs),len(costs[0])
    u,v,p,way = [0]*(n+1),[0]*(m+1),[0]*(m+1),[0]*(m+1)
    for i in range(1,n+1):
        p[0],j = i,0
        slack,seen = [10**12]*(m+1),set()
        while p[j]:
            seen.add(j)
            a = p[j]
            delta = 10**12
            for b in range(1,m+1):
                if b in seen:
                    continue
                d = costs[a-1][b-1]-u[a]-v[b]
                if d < slack[b]:
                    slack[b],way[b] = d,j
                if slack[b] < delta:
                    delta,next_j = slack[b],b
            for b in range(m+1):
                if b in seen:
                    u[p[b]] += delta
                    v[b] -= delta
                else:
                    slack[b] -= delta
            j = next_j
        while j:
            prev = way[j]
            p[j] = p[prev]
            j = prev
    out = [None]*n
    for b,a in enumerate(p[1:]):
        if a:
            out[a-1] = b
    return out


def cost(row,slot,plan):
    start,doctor = slot
    if start is None:
        # One lost visit outweighs the entire queue's delay costs.
        return 10**7 + (400000 if row['arrived'] else 0) + (18-row['id'])*50
    wait = start-row['booked']
    if (wait < 0 or start+DURATION > row['deadline'] or (row['fixed'] and wait)
        or (doctor and (not row['transfer'] or plan=='continuity'))):
        return 10**10
    penalty = (120000 if plan=='stable' else 0) if wait or doctor else 0
    return penalty + (wait*60+wait*wait)*(3 if row['arrived'] else 1) + doctor*600


def summarize(rows):
    waits = [r['start']-r['booked'] for r in rows if r['start'] is not None]
    return dict(scheduled=len(waits), callbacks=len(rows)-len(waits),
                average=round(sum(waits)/len(waits),1) if waits else None,
                minutes=sum(waits), maximum=max(waits,default=None),
                transfers=sum(r['doctor']==1 for r in rows),
                changes=sum(r['start']!=r['booked'] or bool(r['doctor']) for r in rows))


def schedule(s,plan,*,offer_cover=False):
    people = patients(s)
    slots = [(t,0) for t in range(((s.delay+14)//15)*15,CLOSE,15)]
    available=sorted((*COVER,*s.extra))
    if plan in ('fifo','greedy'):
        if plan=='greedy' and s.cover:
            slots=sorted(slots+[(t,1) for t in available])
        chosen = []
        for r in people:
            # Same hard constraints, first-come order, optional cover.
            slot = next((x for x in slots if cost(r,x,plan)<10**10),None)
            if slot:
                slots.remove(slot)
            chosen.append(slot or (None,None))
    else:
        if s.cover:
            slots += [(t,1) for t in available]
        optional = set()
        if offer_cover and s.cover and plan != 'continuity':
            optional = {t for t in range(0,CLOSE,DURATION) if t >= s.request_from and t not in available}
            slots += [(t,1) for t in sorted(optional)]
        slots += [(None,None)]*len(people)
        def priority(r,x):
            base=cost(r,x,plan)
            if not optional or base>=10**10:
                return base
            # All secondary costs over 18 visits together are below 20M.
            # Buy a slot only if it saves a visit. One more callback costs
            # more than all 15 possible new slots and all secondary costs.
            if x[0] is None:
                return 500_000_000+base
            return base+(20_000_000 if x[1]==1 and x[0] in optional else 0)
        idx = assign([[priority(r,x) for x in slots] for r in people])
        chosen = [slots[j] for j in idx]
    for r,(t,d) in zip(people,chosen):
        r.update(start=t,doctor=d)
        if t is None:
            valid=[x for x in [(a,0) for a in range(((s.delay+14)//15)*15,CLOSE,15)]+
                   ([(a,1) for a in available] if s.cover and plan!='fifo' else []) if cost(r,x,plan)<10**10]
            if r['deadline'] < r['booked']+DURATION:
                why="The departure limit is earlier than the end of the booked visit."
            elif r['fixed'] and not valid:
                why="The booked time is locked and no eligible doctor is free at that time."
            elif not valid:
                why="No eligible slot fits between the booking and departure limit."
            else:
                why=f"All {len(valid)} eligible slots are allocated. The plan favours keeping visits and limiting delays."
        elif d:
            why = "Eligible for cover. This slot uses Dr Meera’s spare capacity."
        elif t == r['booked']:
            why = "Original slot retained with Dr Pradeep."
        else:
            why = f"Dr Pradeep’s queue shifted. The new slot starts {t-r['booked']} minutes later."
        r.update(reason=why)
    return dict(rows=people,**summarize(people))


def report(s):
    return {plan:schedule(s,plan) for plan in ('fifo','greedy',*PLANS)}



def return_window(s):
    """Find the latest possible return that fits everyone under this plan.

    A later arrival only removes slots. Search the 21 quarter-hour boundaries
    for the last feasible one, then compute the adjacent counterexample.
    """
    def check(delay):
        return schedule(s.model_copy(update={'delay':delay}),s.plan)
    low,high=-1,CLOSE//DURATION+1
    while high-low>1:
        mid=(low+high)//2
        if check(mid*DURATION)['callbacks']:
            high=mid
        else:
            low=mid
    if low<0:
        first=check(0)
        return dict(latest=None,missed=first['callbacks'],next_fit=None,recovered=[])
    t=low*DURATION
    solution=check(t)
    current=check(s.delay)
    return dict(latest=t,missed=0,next_fit=check(t+DURATION)['scheduled'] if t<CLOSE else None,
                recovered=[dict(id=r['id'],start=solution['rows'][r['id']-1]['start'])
                           for r in current['rows'] if r['start'] is None])

def cover_offer(s, current=None):
    """Find the fewest additional quarter hours attaining the best possible count.

    Existing cover slots stay available. Never change the delayed doctor's
    start, any patient constraint, or the selected plan. All new supply is
    hypothetical until staff confirm. Return the same schedule the UI previews.
    """
    current=current or schedule(s,s.plan)
    def unchanged(reason):
        return dict(reason=reason, slots=[], recovered=[], displaced=[], changes=[],
                    scheduled=current['scheduled'], callbacks=current['callbacks'])
    if not current['callbacks']:
        return unchanged("Everyone already fits. No extra cover is needed.")
    if not s.cover or s.plan=='continuity':
        return unchanged("Cover is off for this plan. Choose a plan with cover to explore extra slots.")
    optimum=schedule(s,s.plan,offer_cover=True)
    added=sorted(r['start'] for r in optimum['rows'] if r['doctor']==1
                 and r['start'] not in COVER and r['start'] not in s.extra)
    if not added:
        return unchanged("No remaining slot with Dr Meera can save another visit under these constraints.")
    candidate=s.model_copy(update={'extra':sorted(s.extra+added)})
    result=schedule(candidate,s.plan)
    changes=[dict(id=a['id'],before=a['start'],after=b['start'],was=a['doctor'],doctor=b['doctor'])
             for a,b in zip(current['rows'],result['rows'])
             if (a['start'],a['doctor'])!=(b['start'],b['doctor'])]
    gain=result['scheduled']-current['scheduled']
    return dict(reason=f"{gain} additional {'visit fits' if gain==1 else 'visits fit'} with {len(added)*15} extra minutes of cover.",
                slots=added, recovered=[c['id'] for c in changes if c['before'] is None],
                displaced=[c['id'] for c in changes if c['after'] is None],
                changes=changes,scheduled=result['scheduled'],callbacks=result['callbacks'])


def alternatives(s):
    """Compare the same plan with and without the cover clinician."""
    other=s.model_copy(update={'cover':not s.cover})
    compared=schedule(other,s.plan)
    return dict(cover=other.cover,scheduled=compared['scheduled'],callbacks=compared['callbacks'],
                maximum=compared['maximum'],transfers=compared['transfers'])
