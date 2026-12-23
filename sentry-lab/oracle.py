"""Independent feasibility and headcount checks for QueueRescue's synthetic desk.

This module only uses the standard library. It takes the returned scenario as
given. It does not verify the user's intent, the interpretation of the command,
the secondary waiting-time objective, or a particular tie break.
"""
from collections import deque

VISITS = range(1, 19)
TICKS = range(0, 300, 15)
STAFFED = {15, 45, 75, 120, 180}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def graph(scenario, extra=()):
    """Edges connect visit IDs to legal (minutes from noon, clinician) pairs."""
    slots = [(t, 0) for t in TICKS if t >= scenario['delay']]
    if scenario['cover'] and scenario['plan'] != 'continuity':
        slots += [(t, 1) for t in sorted(STAFFED.union(scenario['extra'], extra))]
    fixed = set(scenario['locked'])
    if scenario['protect']:
        fixed.update([1, 2, 3, 4])
    original_only = {2, 7, 12, 16}.union(scenario['declined'])
    edges = {}
    for i in VISITS:
        booked = 15 * (i - 1)
        latest = scenario['deadlines'].get(str(i), 300) - 15
        if i in fixed:
            latest = min(latest, booked)
        edges[i] = [(t, d) for t, d in slots
                    if booked <= t <= latest and (d == 0 or i not in original_only)]
    return edges


def certificate(edges):
    """Find a matching and an equally small vertex cover via alternating paths."""
    owner = {}

    def assign(i, seen):
        for slot in edges[i]:
            if slot in seen:
                continue
            seen.add(slot)
            if slot not in owner or assign(owner[slot], seen):
                owner[slot] = i
                return True
        return False

    for i in VISITS:
        assign(i, set())

    # Reachable visits and slots from unmatched visits. Traverse each edge
    # to a slot, then travel back only to that slot's matched visit.
    reachable = set(VISITS).difference(owner.values())
    queue = deque(sorted(reachable))
    reached_slots = set()
    while queue:
        for slot in edges[queue.popleft()]:
            reached_slots.add(slot)
            require(slot in owner, 'augmenting path still present')
            if owner[slot] not in reachable:
                reachable.add(owner[slot])
                queue.append(owner[slot])

    visit_cover = set(VISITS) - reachable
    # Every legal edge touches at least one vertex in the cover. Each such
    # vertex can serve at most one assignment, giving an upper bound.
    require(all(i in visit_cover or slot in reached_slots
                for i in VISITS for slot in edges[i]), 'uncovered edge')
    require(len(visit_cover) + len(reached_slots) == len(owner), 'loose bound')
    return dict(visits=sorted(visit_cover), slots=sorted(reached_slots), bound=len(owner))


def check_rows(rows, edges, summary, bound):
    used = set()
    for i, (start, doctor) in rows.items():
        if start is None and doctor is None:
            continue
        require(type(start) is int and type(doctor) is int and
                (start, doctor) in edges[i], 'ineligible assignment')
        require((start, doctor) not in used, 'double booking')
        used.add((start, doctor))
    require(len(used) == summary['scheduled'] == bound, 'count or optimality mismatch')
    require(len(VISITS) - bound == summary['callbacks'], 'callback mismatch')


def inspect_plan(payload, details=False):
    s, offer = payload['scenario'], payload['offer']
    require(s['plan'] in ('stable', 'continuity', 'balanced'), 'unknown plan')
    base = payload['plans'][s['plan']]
    rows = {r['id']: (r['start'], r['doctor']) for r in base['rows']}
    require(len(base['rows']) == len(VISITS) and set(rows) == set(VISITS),
            'missing or duplicate visits')
    optional = set()
    if s['cover'] and s['plan'] != 'continuity':
        optional = {t for t in TICKS if t >= s['request_from']} - STAFFED - set(s['extra'])
    added = offer['slots']
    require(all(type(t) is int and t in optional for t in added) and
            added == sorted(set(added)), 'illegal cover request')

    before_graph = graph(s)
    before = certificate(before_graph)
    check_rows(rows, before_graph, base, before['bound'])
    updated = rows.copy()
    changed = set()
    for c in offer['changes']:
        i = c['id']
        require(i in rows and i not in changed, 'unknown or duplicate change')
        require((c['before'], c['was']) == rows[i], 'stale change')
        updated[i] = (c['after'], c['doctor'])
        require(updated[i] != rows[i], 'empty change')
        changed.add(i)
    for field, assignment in [('recovered', rows), ('displaced', updated)]:
        require(sorted(offer[field]) == sorted(i for i in changed if assignment[i][0] is None),
                field + ' mismatch')

    # The upper bound allows ALL extra staffing. The actual assignment
    # must attain it using only the proposed slots. Removing k proposed
    # slots could lose at most k visits, so the gain is a lower bound on k.
    after = certificate(graph(s, optional))
    check_rows(updated, graph(s, added), offer, after['bound'])
    require(len(added) == after['bound'] - before['bound'], 'unnecessary extra slots')
    summary = dict(scheduled=base['scheduled'], after=offer['scheduled'], added=len(added),
                   before_bound=before['bound'], after_bound=after['bound'])
    if details:
        summary.update(before_cover=before, after_cover=after, base_rows=rows, proposed_rows=updated)
    return summary


def validate(payload, details=False):
    """Check both rosters from a dashboard response. Raise ValueError on failure."""
    try:
        return inspect_plan(payload, details)
    except (TypeError, KeyError, IndexError, AttributeError) as error:
        raise ValueError('malformed scheduling response') from error
