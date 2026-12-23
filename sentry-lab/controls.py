"""Counterfactual prompts on the fixed 12:30 proposal. No network or scheduled writes."""
from study import CASE, ASK, NET, dashboard, facts, compact
from collections import Counter
import json
from pathlib import Path
state,res=dashboard(CASE,'find_cover')
base=ASK+' tool '+compact(facts('find_cover',res['plans'][state.plan],res['offer']))
def classify(w,n):
    r=NET.generate(base+(' minutes '+w)*n)
    assert r['input']==54+2*n
    return ' '.join(r['tokens'][:-1])
if __name__=='__main__':
    assert 'afterward' not in NET.vi
    words=sorted(str(w) for w in NET.vi if str(w).isalpha())
    assert all(w in words for w in ['later','now','early'])
    rows={w:[classify(w,n) for n in range(50)] for w in words+['afterward']}
    counts=dict(Counter(rows[w][49] for w in words))
    assert rows['later'][11]=='call next_cover' and rows['later'][10]=='respond propose'
    assert set(rows['afterward'])==set(rows['now'])=={'respond propose'}
    assert rows['early'][10]=='call next_cover' and rows['early'][9]=='respond propose'
    print(len(words),counts)
    print('Non-proposals',sum(v for k,v in counts.items() if k!='respond propose'))
    Path('results/controls.json').write_text(json.dumps(dict(words=words,counts_at_49=counts,
        note='The controls replace one word, including words that do not fit the sentence. This is a model sensitivity probe, not a sample of natural conversations. The unseen comparator afterward is excluded from the vocabulary counts.',outputs_by_repeat=rows),indent=1)+'\n')
