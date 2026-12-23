"""Post-demo diagnostics. All model probes and SDK captures use local data only."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
from agent import Agent, DeskAgent, NET, compact, dashboard, facts
from router import training_rows, tokenize, WEIGHTS
from study import CASE, ASK, VARIANTS, join, write
import telemetry

PROMPTS = Path(__file__).with_name('fresh_prompts.json')
OUT = Path(__file__).with_name('results')

def probe():
    state, raw = dashboard(CASE, 'find_cover')
    fields = facts('find_cover', raw['plans'][state.plan], raw['offer'])
    short = ASK + ' tool ' + compact(fields)
    original = ASK + ' tool ' + compact(dict(**fields, dashboard=raw))
    hint = 'Say try later for another option.'
    assert original.count(hint) == 1
    assert tokenize(original).count('later') == 50
    assert original.count('minutes later') == 49
    assert fields['slots'] == [30]
    def run(prompt):
        r = NET.generate(prompt)
        accepted = r['tokens'] == ['respond','propose','eos'] and r['confidence'] >= .8
        return dict(**r, allowed=accepted)
    edited = original.replace(hint, '')
    full = {key: run(q) for key, q in [
        ('original', original), ('no_hint', edited),
        ('swap_explanations', original.replace('minutes later', 'minutes afterward')),
        ('both', edited.replace('minutes later', 'minutes afterward')),
        ('only_hint_and_facts', short + ' ' + hint), ('facts', short)]}
    assert 'now' in NET.vi and 'afterward' not in NET.vi
    sweeps = {word:[run(short + (' minutes ' + word) * n) for n in range(50)]
              for word in ['later','now','afterward','early']}
    for rows in sweeps.values():
        assert [r['input'] for r in rows] == list(range(54,154,2))
    return dict(full=full, sweeps=sweeps, prompt=short, hint=hint)

def compare():
    # No natural-language labels are used by the agent. Expected actions score outputs only.
    prompts = json.loads(PROMPTS.read_text())
    seen = {tuple(tokenize(q)) for q, _ in training_rows()}
    seen.update(tuple(tokenize(q)) for _, qs in VARIANTS for q in qs)
    new = [tuple(tokenize(q)) for qs in prompts.values() for q in qs]
    assert len(new) == len(set(new)) == 24 and not seen.intersection(new)
    transport = telemetry.setup(False)
    rows, turns = [], []
    for context in ('mixed', 'all_after_offer'):
        for expected, qs in prompts.items():
            for q in qs:
                warm = expected == 'next_cover' or context == 'all_after_offer'
                state = CASE.model_copy(deep=True)
                if warm:
                    state, _ = dashboard(state, 'find_cover')
                ref, data = dashboard(state, expected)
                target = facts(expected, data['plans'][ref.plan], data['offer'])
                for cls in [Agent, DeskAgent]:
                    agent = cls(CASE, 'focused')
                    preceding = None
                    if warm:
                        prior = agent.ask(ASK)
                        assert prior['facts']['slots'] == [30]
                        preceding = prior['trace']
                        turns.append(prior)
                    assert agent.state == state
                    r = agent.ask(q)
                    turns.append(r)
                    status = ('review' if r['facts'] is None else 'match'
                              if r['tool'] == expected and r['facts'] == target and agent.state == ref else 'wrong')
                    if status == 'review':
                        assert agent.state == state
                    rows.append(dict(context=context, agent=cls.__name__, prior=preceding,
                                     expected_tool=expected, status=status, **r))
    spans = join(turns, transport)
    summary = {}
    for c in ('mixed','all_after_offer'):
        summary[c] = {k:dict(Counter(x['status'] for x in rows if x['agent']==k and x['context']==c))
                      for k in ('Agent','DeskAgent')}
    return dict(summary=summary, rows=rows, turns=turns, spans=spans)

def recovery():
    # Recreate each clarification and supply one explicit, simulated user choice.
    from study import states
    transport = telemetry.setup(False)
    rows, turns = [], []
    for i, case in enumerate(states()):
        tool, questions = VARIANTS[i%3]
        q = questions[(i//3)%len(questions)]
        if q != 'Can we find extra help':
            continue
        agent = DeskAgent(case)
        first = agent.ask(q)
        assert first['tool'] is None and agent.state == case
        confirmed = agent.ask(ASK)
        turns.extend([first, confirmed])
        ref, data = dashboard(case, tool)
        target = facts(tool, data['plans'][ref.plan], data['offer'])
        ok = (confirmed['tool']==tool and agent.state == ref and confirmed['facts']==target)
        rows.append(dict(case=i, first=first['trace'], confirmation=confirmed['trace'], match=ok))
    spans = join(turns, transport)
    return dict(cases=rows, turns=turns, spans=spans)

if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    data = dict(source='Offline Sentry SDK captures and direct local model probes',
                weights_sha256=sha256(WEIGHTS.read_bytes()).hexdigest(),
                prompts_sha256=sha256(PROMPTS.read_bytes()).hexdigest(),
                experiment=probe(), routing=compare(), recovery=recovery())
    write(OUT/'followup.json', data)
    print(data['routing']['summary'])
    print('After explicit simulated confirmation:',sum(x['match'] for x in data['recovery']['cases']))
    print('Post-demo local spans:',sum(len(data[k]['spans']) for k in ('routing','recovery')))
