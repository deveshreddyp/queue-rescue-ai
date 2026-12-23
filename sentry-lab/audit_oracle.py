"""Exercise the independent oracle. Run beside oracle.py with python audit_oracle.py."""
from copy import deepcopy
from pathlib import Path
from random import Random
import json
import sys

from oracle import STAFFED, TICKS, VISITS, certificate, graph, require, validate

HERE = Path(__file__).resolve().parent
if (HERE.parent / 'rescue').is_dir():
    sys.path.insert(0, str(HERE.parent))
from rescue import planner as p


def shifts():
    # 3 demo states, all quarter-hour delays for every plan with/without
    # reserved staffing, then 111 mixed cases including off-grid limits.
    for t in (0, 45, 75):
        yield p.Scenario(delay=120, deadlines={'14': 210}, request_from=t)
    plans = ['balanced', 'continuity', 'stable']
    for mode in plans:
        for staff in [False, True]:
            for t in range(0, 301, 15):
                yield p.Scenario(delay=t, plan=mode, cover=staff)
    rng = Random(20261223)
    for n in range(111):
        ids = rng.sample(VISITS, rng.randint(1, 6))
        yield p.Scenario(
            plan=plans[n % 3], delay=rng.randint(0, 300), protect=bool(n % 2),
            deadlines={str(i): min(300, (i - 1) * 15 + rng.randint(0, 130)) for i in ids},
            locked=rng.sample(VISITS, rng.randint(0, 5)),
            declined=rng.sample(VISITS, rng.randint(0, 8)),
            cover=n % 7 != 0, request_from=rng.randint(0, 300),
            extra=rng.sample(sorted(set(TICKS) - STAFFED), rng.randint(0, 4)))


def selected(s):
    main = p.schedule(s, s.plan)
    return dict(scenario=s.model_dump(), plans={s.plan: main}, offer=p.cover_offer(s, main))


def corruptions(demo):
    """Alter one field at a time, keeping all other fields intact."""
    tests = [
        (['plans', 'balanced', 'rows', 0, 'start'], 45, 'double booking'),
        (['plans', 'balanced', 'rows', 1, 'doctor'], 1, 'ineligible assignment'),
        (['plans', 'balanced', 'scheduled'], 18, 'count or optimality mismatch'),
        (['offer', 'changes', 0, 'before'], 30, 'stale change'),
        (['offer', 'changes', 0, 'after'], 45, 'empty change'),
        (['offer', 'changes', 2, 'after'], 45, 'ineligible assignment'),
        (['offer', 'slots'], [0], 'ineligible assignment'),
        (['offer', 'slots'], [0, 30], 'unnecessary extra slots'),
        (['offer', 'recovered'], [3], 'recovered mismatch'),
        (['offer', 'callbacks'], 1, 'callback mismatch'),
        (['scenario', 'request_from'], 45, 'illegal cover request'),
        (['scenario', 'deadlines', '14'], 209, 'ineligible assignment'),
    ]
    results = []
    for path, value, expected in tests:
        bad = deepcopy(demo)
        parent = bad
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = value
        try:
            validate(bad)
        except ValueError as e:
            require(str(e) == expected, f'{path} was rejected for a different reason: {e}')
            results.append(dict(path=path, replacement=value, rejected=expected))
        else:
            raise AssertionError(f'accepted corrupted field {path}')
    return results


def audit():
    cases = list(shifts())
    require(len(set(s.model_dump_json() for s in cases)) == len(cases) == 240, 'case count')
    demo = selected(cases[0])
    witness = validate(demo, details=True)
    sweep = {}
    for t in sorted(set(TICKS) - STAFFED):
        edges = graph(demo['scenario'], [t])
        sweep[t] = dict(bound=certificate(edges)['bound'],
                        eligible=[i for i in VISITS if (t, 1) in edges[i]])
    rows = []
    for s in cases:
        result = validate(selected(s))
        rows.append([result['scheduled'], result['after'], result['added']])
    return dict(shifts=len(cases), assignments_checked=len(cases) * 2 * len(VISITS),
                improved=sum(added > 0 for _, _, added in rows),
                max_extra=max(added for _, _, added in rows),
                fields=['current', 'proposed', 'additional slots'], rows=rows,
                demo=witness, one_extra_slot=sweep, corruptions=corruptions(demo))


if __name__ == '__main__':
    saved = HERE / 'oracle.json'
    data = audit()
    record = json.dumps(data, separators=(',', ':')) + '\n'
    if sys.argv[1:] == ['--record']:
        saved.write_text(record, encoding='utf8')
    elif sys.argv[1:]:
        raise SystemExit('usage: python audit_oracle.py [--record]')
    else:
        require(record == saved.read_text(encoding='utf8'), 'different from recorded evidence')
    print(f"{data['shifts']} shifts passed, {data['improved']} improved with extra cover, "
          f"{len(data['corruptions'])} deliberately corrupted responses rejected")
