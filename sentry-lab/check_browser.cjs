// Execute with Node from sentry-lab. No web requests or patient records.
const fs=require('node:fs'), assert=require('node:assert/strict'),vm=require('node:vm');
const page=vm.createContext({});
for (const file of ['queue-router','guard','trial'])vm.runInContext(fs.readFileSync(__dirname+'/../public/sentry/'+file+'.js','utf8'),page)
const data=vm.runInContext('trials',page)
const run=vm.runInContext('revisedChoice',page)
let combined=0,separate=0,changed=0,lost=0;
for (let i=0;i<data.length;i++){
 const t=data[i],q=data[i-i%3];
 assert.equal(run(t.text,15).label,t.v2[0]);
 if(t.family==='handoff'){
  assert(t.text.endsWith(q.text))
  const note=t.text.slice(0,-q.text.length).trim()
  assert.equal(note+' '+q.text,t.text)
  combined+=Number(t.v2[1]==='wrong')
  separate+=Number(q.v2[1]==='wrong')
  changed+=Number(t.v2[0]!==q.v2[0])
  lost+=Number(q.v2[1]==='wrong'&&t.v2[1]==='correct')
 }
}
assert.equal(data.length,600)
assert.deepEqual([combined,separate,changed,lost],[17,6,38,3])
console.log({parity:data.length,combined,separate,changed,lost})
