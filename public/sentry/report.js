'use strict';
const $=id=>document.getElementById(id);
function btn(parent,title,fn){
 const b=document.createElement('button');b.textContent=title;b.onclick=fn;$(parent).append(b);return b;
}
const mark=(id,v)=>Array.from($(id).children).forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===String(v)));
const label={find_cover:'Find cover',check_queue:'Count visits',next_cover:'Try a later offer',clarify:'Clarify'};
function pair(n){
 mark('steps',n);
 const pairRows=boundary.filter(r=>r.copies===n);
 $('count').textContent=pairRows[0].input+' input tokens'+(n?' each.':'.');
 $('headline').textContent=!n?'One shared control.':pairRows[0].decisions[1][0]!==pairRows[1].decisions[1][0]?'Two different decisions.':pairRows[0].facts?'Both proposals pass.':'Same proposal. One blocked.';
 $('traces').innerHTML=['later','now'].map(term=>{
 const r=boundary.find(r=>r.copies===n&&(!n||r.term===term)), action=r.decisions[1].slice(0,2).join(' ');
 const bars=r.spans.map(([name,start,ms])=>'<div class="flex tag"><span>'+name+'</span><b>'+ms.toFixed(3)+' ms</b></div><div class="track"><i style="background:#167b72;margin-left:'+Math.max(0,start/r.ms*100)+'%;width:'+100*ms/r.ms+'%"></i></div>').join('');
 const reason=r.flag?'Wrong action above 0.80':r.score<.80?'Below threshold':'Approved by planner';
 return '<div class="card"><small>'+n+' × minutes '+term+'</small><b class="num '+(r.facts?'accent':'warn')+'">'+action+'</b><div class="flex"><b>'+r.score.toFixed(4)+' confidence</b><span class="pill '+(r.facts?'':'bad')+'">'+(r.facts?'Show 12:30':'Blocked')+'</span></div><p>'+reason+'</p><p class="tag">'+r.input+' input · '+r.output+' output tokens · '+r.ms.toFixed(2)+' ms</p>'+bars+'<code class="trace">'+r.trace+'</code></div>'
 }).join('')
}
for(const n of [0,8,9,10,11,12,13,49])btn('steps',String(n),()=>pair(n)).dataset.v=n;
pair(13);
const versions=['v1','v2','v3'],conditions={all:'All messages',direct:'Direct',handoff:'With note',noisy:'With typo'},outcomes={wrong:'Wrong call',correct:'Correct',defer:'Deferred'};
let current=115;
function scores(f){
 mark('filters',f);
 const sub=trials.filter(t=>f==='all'||f===t.family);
 $('scores').innerHTML=versions.map(k=>{
 const rows=sub.map(t=>t[k]),counts=['correct','wrong','defer'].map(s=>rows.filter(r=>r[1]===s).length);
 const ms=rows.map(r=>r[4]).sort((a,b)=>a-b),med=(ms[ms.length/2]+ms[ms.length/2-1])/2;
 return '<div class="card"><small>'+k+' · '+({v1:'Original',v2:'Retained over v3',v3:'Rejected'})[k]+'</small><b class="num">'+counts[0]+' / '+rows.length+' correct</b><div class="track">'+counts.map((n,i)=>'<i style="background:'+['#047967','#ba4a23','#93a4ad'][i]+';width:'+100*n/rows.length+'%"></i>').join('')+'</div><div class="flex"><b class="warn">'+counts[1]+' wrong calls</b><span>'+counts[2]+' deferred</span></div><div class="tag">Median '+med.toFixed(1)+' ms · p95 '+ms[Math.ceil(.95*ms.length)-1].toFixed(1)+' ms</div></div>'
 }).join('');
}
for(let [k,v] of Object.entries(conditions))btn('filters',v,()=>scores(k)).dataset.v=k;
scores('all');
trials.forEach((t,i)=>$('pick').add(new Option(t.id,i)));
function show(i,save=true){
 current=(i+trials.length)%trials.length;
 let t=trials[current];$('pick').value=current;
 if(save)history.replaceState(null,'','#'+t.id);
 $('req').textContent='“'+t.text+'”';$('expect').textContent='Expected · '+label[t.label];
 $('actions').innerHTML=versions.map(k=>{
 let [a,o,reason,trace,ms,model,tool]=t[k];
 return '<div class="card"><small>'+k+'</small><h3>'+label[a]+'</h3><span class="pill '+(o==='correct'?'':'bad')+'">'+outcomes[o]+'</span><p><code>'+reason+'</code></p><div class="tag">Agent '+ms+' ms<br>Classifier '+model+' ms<br>Tool '+(tool===null?'—':tool+' ms')+'</div><code class="trace">'+trace+'</code></div>'
 }).join('');
 $('variants').replaceChildren();
 let base=current-current%3;
 for(let n=base;n<base+3;n++)btn('variants',trials[n].id+' · '+conditions[trials[n].family],()=>show(n)).dataset.v=n;
 mark('variants',current);
}
$('pick').onchange=()=>show(+$('pick').value);
$('prev').onclick=()=>show(current-1);$('next').onclick=()=>show(current+1);
document.querySelectorAll('[data-eg]').forEach(b=>b.onclick=()=>show(+b.dataset.eg.slice(1)-1));
function link(){
 let i=trials.findIndex(t=>'#'+t.id===location.hash);
 if(i>=0){show(i,false);$('case').scrollIntoView()}
}
show(115,false);link();addEventListener('hashchange',link);
const a0=$('ask').value,h0=$('note').value;
function live(){
 let q=$('ask').value.trim(),hint=$('note').value.trim(),both=[hint,q].filter(Boolean).join(' ');
 $('live').innerHTML=[both,q,q].map((text,i)=>{
 let start=performance.now(),r=q?(i===2?QueueV4.explain(text):revisedChoice(text,15)):{label:'clarify',reason:'empty'},elapsed=performance.now()-start;
 return '<div class="card"><small>'+['v2 · Note + request','v2 · Request only','v4 · Request only'][i]+'</small><b class="num">'+label[r.label]+'</b><code>'+r.reason+'</code><p class="tag">'+(q?elapsed.toFixed(2)+' ms in browser':'Enter a request')+'</p></div>'
 }).join('');
 $('answer').textContent='No check selected. No booking changes are possible.';
}
$('note').oninput=$('ask').oninput=live;
$('demo').onclick=()=>{$('ask').value=a0;$('note').value=h0;live()};
const examples={"R020": ["The same ticket appeared twice.", "Take the last entry off the callback list."], "R060": ["A later lunch was discussed at the team huddle.", "Any openings for an extra pair of hands today?"], "R106": ["A visitor is carrying a tablet.", "What's the Wi-Fi password in reception?"]};
for(const [id,key] of Object.entries({lunch:'R060',recovery:'R020',regress:'R106'})){
 $(id).onclick=()=>{[$('note').value,$('ask').value]=examples[key];live()};
}
$('clear').onclick=()=>{$('note').value='';live()};
$('load').onclick=()=>{
 const row=trials[current],base=trials[current-current%3];
 $('ask').value=row.family==='handoff'?base.text:row.text;
 $('note').value=row.family==='handoff'?row.text.slice(0,-base.text.length).trim():'';
 live()
};
const readouts={check_queue:'17 of 18 visits fit. One needs a callback.',find_cover:'The first feasible proposal is 12:30 PM. With that extra slot, all 18 visits fit.',next_cover:'The next feasible proposal after 12:30 PM is 1:00 PM. All 18 visits would fit.'};
for(const k of Object.keys(readouts))btn('confirm',label[k],()=>{$('answer').textContent='Fixed example · '+readouts[k]+' No changes made.'});
btn('confirm','None · ask for clarification',()=>{$('answer').textContent='No tool selected. Ask for clarification or refer the request to staff.'});
live();
