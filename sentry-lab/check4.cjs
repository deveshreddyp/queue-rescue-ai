/* Compare the actual browser policies with the recorded Python tool dispatches. */
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.join(__dirname,'../public/sentry');
const sandbox = vm.createContext({});
for (const file of ['queue-router','guard','round','model4','replays']) {
  vm.runInContext(fs.readFileSync(path.join(root,file+'.js'),'utf8'),sandbox);
}
const {rows, stats, retained} = vm.runInContext('round',sandbox);
const replay = vm.runInContext('replays',sandbox);
assert.equal(rows.length,160);
assert.equal(rows.filter(r=>r.duplicate).map(r=>r.id).join(','),'R099');
assert.equal(retained,'v4');
const totals = {joined:[0,0,0], base:[0,0,0], candidate:[0,0,0]};
let matches=0;
for (const r of rows) {
  const labels = {
    joined:sandbox.revisedChoice(r.note+' '+r.text,15).label,
    base:sandbox.revisedChoice(r.text,15).label,
    candidate:sandbox.QueueV4.predict(r.text)
  };
  for (const [k,choice] of Object.entries(labels)) {
    assert.equal(choice,r[k],r.id+' '+k);
    if (replay[r.id]) {
      const s = replay[r.id][k];
      assert.equal(s.call||'clarify',choice);
      assert.equal(s.http,200);
      assert.notEqual(s.id,r[k+'Trace']);
      matches++;
    }
    if (!r.duplicate) totals[k][choice===r.label?0:choice==='clarify'?2:1]++;
  }
}
assert.equal(matches,12);
assert.deepEqual(totals,JSON.parse(JSON.stringify(stats.label)));
assert.deepEqual(totals,JSON.parse(JSON.stringify(stats.reader)));
console.log('480 browser decisions match the recorded actions. 12 replays verified.',totals);
