"""Export the optional no-network browser version. Run from the model directory."""
import json
from pathlib import Path

from alternative import LABELS, STOP, VETO, Router

def export():
    r = Router()
    metadata = dict(labels=LABELS, stop=sorted(STOP), veto=VETO.pattern,
                    weights={k: w.round(10).tolist() for k,w in zip(r.index,r.weights)})
    data = json.dumps(metadata, separators=(',', ':'), allow_nan=False)
    header = '// Rebuild with export_browser.py. No telemetry.\n'
    return header + SCRIPT.replace('/*DATA*/', data)

SCRIPT = r"""
(function () {
  'use strict';
  const {labels, stop, veto, weights} = /*DATA*/;
  const ignore = new Set(stop), policy = new RegExp(veto);
  function explain(text) {
    if (typeof text !== 'string' || Array.from(text).length > 512)
      return {label:'clarify', reason:'input_limit', scores:{}};
    const normalized = text.normalize('NFKC').toLowerCase().replaceAll('ß','ss');
    const tokens = normalized.match(/[a-z0-9]+/g) || [];
    const words = tokens.filter(w => !ignore.has(w));
    const features = new Map();
    for (const word of words) {
      features.set('w:'+word, 1);
      const pad = '^'+word+'$';
      for (const n of [3,4]) {
        for (let i=0; i+n<=pad.length; i++) {
          features.set('c:'+pad.slice(i,i+n), .65/Math.sqrt(word.length));
        }
      }
    }
    for (let i=1; i<words.length; i++)
      features.set('p:'+words[i-1]+' '+words[i], .65);
    let norm2 = 0;
    const sums = labels.map(() => 0);
    for (const [key,value] of features) {
      if (!Object.hasOwn(weights,key)) continue;
      norm2 += value*value;
      weights[key].forEach((w,i) => {sums[i] += value*w;});
    }
    const raw = sums.map(v => v/(Math.sqrt(norm2)||1));
    const scores = Object.fromEntries(labels.map((k,i) => [k, +raw[i].toFixed(6)]));
    const [first,second] = raw.map((_,i) => i).sort((a,b) => raw[b]-raw[a]);
    if (policy.test(tokens.join(' ')))
      return {label:'clarify', reason:'policy', scores};
    if (raw[first] < .22 || raw[first]-raw[second] < .10)
      return {label:'clarify', reason:'low_margin', scores};
    return {label:labels[first], reason:'classifier', scores};
  }
  globalThis.QueueRouter = Object.freeze({explain, predict: text => explain(text).label});
})();
"""
if __name__ == '__main__':
    Path('queue-router.js').write_text(export(), encoding='utf8')
