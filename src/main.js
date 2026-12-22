import '@fontsource-variable/dm-sans'
import '@fontsource-variable/noto-sans-telugu'
import '@fontsource-variable/noto-sans-kannada'
import '@fontsource-variable/noto-sans-devanagari'
import './style.css'
import {createIcons,PanelsTopLeft,MessagesSquare,History,FlaskConical,CircleHelp,CalendarDays,RotateCcw,SlidersHorizontal,ChartNoAxesColumn,Search,AudioLines,Mic,ArrowUp,ArrowRight,Clock3,UsersRound,PhoneCall,ClockAlert,ChevronRight,Check,CheckCircle2,LockKeyhole,X,Square,Download,Copy,ArrowLeftRight,Timer,UserRoundCheck,TriangleAlert} from 'lucide'
const icons=()=>createIcons({icons:{PanelsTopLeft,MessagesSquare,History,FlaskConical,CircleHelp,CalendarDays,RotateCcw,SlidersHorizontal,ChartNoAxesColumn,Search,AudioLines,Mic,ArrowUp,ArrowRight,Clock3,UsersRound,PhoneCall,ClockAlert,ChevronRight,Check,CheckCircle2,LockKeyhole,X,Square,Download,Copy,ArrowLeftRight,Timer,UserRoundCheck,TriangleAlert}})
const $=id=>document.getElementById(id), dialog=document.querySelector('dialog')
const icon=name=>'<i data-lucide="'+name+'"></i>'
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const clock=t=>t==null?'Call back':(Math.floor(t/60)||12)+':'+String(t%60).padStart(2,'0')+' PM'
const baseline={delay:90,cover:true,protect:false,plan:'balanced',deadlines:{14:210},locked:[]}
const names={balanced:'Balanced',continuity:'Same doctor',stable:'Fewest changes',fifo:'Original queue',greedy:'First available'}
const descriptions={balanced:'Limit long delays and favour arrivals',continuity:'Keep every visit with Dr Pradeep',stable:'Preserve original bookings where possible'}
const langs={en:'English',kn:'Kannada',te:'Telugu',hi:'Hindi'}
const tips={en:['Compare plans','120 min delay','Fit everyone'],hi:['तुलना करें','120 मिनट देरी','मरीज 14 क्यों'],te:['పోల్చండి','120 నిమిషాలు ఆలస్యం','రోగి 14 ఎందుకు'],kn:['ಹೋಲಿಸಿ','120 ನಿಮಿಷ ತಡ','ರೋಗಿ 14 ಏಕೆ']}
const store='qr-desk-v1'
let journal=[]
try{journal=JSON.parse(localStorage.getItem(store)||'[]')}catch{}
let s=journal[0]?.scenario||baseline,capacity,plans,cur,filter='All',pending=false,config,voice,revision=0,timer,active=false
const saved=()=>JSON.stringify(journal[0]?.scenario)===JSON.stringify(s)
const lang=()=>$('language').value
function notify(t){$('toast').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('toast').textContent='',4400)}
function close(){dialog.close()}
function modal(title,body,foot=''){
  $('modal').innerHTML='<div class="line"><h2>'+esc(title)+'</h2><button data-do="close" aria-label="Close">'+icon('x')+'</button></div>'+body+(foot?'<div class="foot">'+foot+'</div>':'')
  if(!dialog.open)dialog.showModal()
  dialog.scrollTop=0;icons()
}
const btn=(op,label,cls='secondary',id='')=>'<button class="'+cls+'" data-do="'+op+'" data-id="'+id+'">'+label+'</button>'
const dr=r=>r.doctor==null?'Unassigned':r.doctor?'Dr Meera':'Dr Pradeep'
const changed=r=>r.start!==r.booked||r.doctor===1
const delta=r=>r.start==null?'Callback':r.start===r.booked?'On time':'+'+(r.start-r.booked)+' min'
const patient=i=>cur.rows[i-1]
const stateText=()=>s.delay+' min delay · '+names[s.plan]+' · '+cur.scheduled+'/18 scheduled'
const mins=n=>n==null?'—':n+' min'
const stat=(ic,color,name,value,detail)=>'<div class="stat"><span class="badge '+color+'">'+icon(ic)+'</span><div><label>'+name+'</label><b>'+value+'</b><small>'+detail+'</small></div></div>'
function render(){
  const a=plans.fifo
  $('incident').innerHTML='<div class="notice">'+icon('clock-alert')+'<strong>Dr Pradeep '+(s.delay?'delayed by '+s.delay+' min':'on time')+'</strong><span> · &nbsp; '+(s.cover?'5 cover slots with Dr Meera':'No cover slots')+'</span></div>'+btn('settings','Adjust '+icon('chevron-right'),'link')
  $('stats').innerHTML=stat('users-round','purple','Visits scheduled',cur.scheduled+'<em> / 18</em>',a.scheduled+' in original queue')+
    stat('timer','green','Average delay',cur.average==null?'—':cur.average+'<em> min</em>','Originally '+mins(a.average))+
    stat('arrow-left-right','blue','Cover visits',cur.transfers,'With Dr Meera')+
    stat('phone-call','amber','Callbacks',cur.callbacks,cur.callbacks?'Staff review needed':'No unresolved visits')
  $('planList').innerHTML='<div class="line"><h2>Recovery plan</h2><span class="flag '+(saved()?'ok':'')+'">'+(saved()?'Applied':'Preview')+'</span></div>'+Object.keys(descriptions).map(k=>btn('choose','<span class="radio"></span><div><b>'+names[k]+'</b><small>'+descriptions[k]+'</small></div><strong>'+plans[k].scheduled+'/18</strong>','plan '+(s.plan===k?'chosen':''),k)).join('')
  $('review').innerHTML=saved()?'View applied plan':('Review changes '+icon('arrow-right'))
  $('saved').innerHTML=journal.length?btn('undo',icon('rotate-ccw')+' Undo last plan','link'):'Changes require your approval'
  const gap=capacity.latest===null?null:s.delay-capacity.latest
  const summary=gap===null?'Some limits prevent a full recovery':gap>0?'Can we avoid a callback?':gap===0?'No spare time left':(-gap)+' min to spare'
  $('capacity').innerHTML=icon('clock')+'<strong>'+summary+'</strong><span>'+(gap===null?'Review constraints':'Latest return for all 18 visits · '+clock(capacity.latest))+'</span><b>Check timing '+icon('chevron-right')+'</b>'
  renderRows();icons()
}
function renderRows(){
  $('filters').innerHTML=['All','Arrived','Callbacks','Changed'].map(f=>btn('filter',f,'tab '+(f===filter?'chosen':''),f)).join('')
  const q=$('search').value.trim().toLowerCase()
  const rows=cur.rows.filter(r=>({All:true,Arrived:r.arrived,Callbacks:r.start==null,Changed:changed(r)})[filter]&&
    (!q||r.name.toLowerCase().includes(q)||Number(q.replace(/^#|^p/,''))===r.id))
  $('rows').innerHTML=rows.map(r=>btn('detail',
    '<span class="person"><span class="initial tone'+r.id%5+'">'+r.name.split(' ').map(x=>x[0]).join('')+'</span><span><b>'+r.name+'</b><small>#'+String(r.id).padStart(2,'0')+' · '+(r.arrived?'Arrived':'Booked')+(r.fixed?' · Locked':'')+(r.deadline<300?' · Leave by '+clock(r.deadline):'')+'</small></span></span>'+
    '<span class="old">'+clock(r.booked)+'</span><b class="new">'+(r.start==null?'—':clock(r.start))+'</b><span class="doc">'+dr(r)+'</span><span class="pill '+(r.start==null?'red':r.start===r.booked?'ok':'')+'">'+delta(r)+'</span>'+icon('chevron-right'),'row',r.id)).join('')||'<p class="empty">No visits match this filter.</p>'
  icons()
}

function detail(id){
  const r=patient(id)
  modal('#'+id+' · '+r.name,
    '<p>'+clock(r.booked)+' → <b>'+clock(r.start)+'</b> · '+dr(r)+'</p><div class="explain">'+r.reason+' '+(r.transfer?'Cover eligible.':'Original doctor only.')+'</div>'+
    '<p>First available with the same staff would give this patient <b>'+(plans.greedy.rows[id-1].start==null?'a callback':clock(plans.greedy.rows[id-1].start))+'</b>.</p>'+
    '<label class="field">Must finish by <select id="limit">'+Array.from({length:21},(_,i)=>i*15).concat(r.deadline%15?[r.deadline]:[]).sort((a,b)=>a-b).map(t=>'<option value="'+t+'" '+(t===r.deadline?'selected':'')+'>'+clock(t)+'</option>').join('')+'</select></label>'+
    '<label class="check"><input type="checkbox" id="fixed" '+(s.locked.includes(id)?'checked':'')+'> Keep booked time or flag a callback</label>'+
    (s.protect&&r.arrived?'<p>Arrived patients are already locked in scenario settings.</p>':''),
    btn('draft','View draft','secondary',id)+btn('update','Recalculate','primary',id))
}
function settings(){
  modal('Edit scenario','<p>18 fictional visits, four checked in, one delayed doctor. Starts round up to 15-minute slots. Nobody moves earlier.</p><label class="field">Dr Pradeep’s delay in minutes<input type="number" id="delay" min="0" max="300" step="1" required value="'+s.delay+'"></label><label class="check"><input type="checkbox" id="cover" '+(s.cover?'checked':'')+'> Use Dr Meera’s five spare slots</label><label class="check"><input type="checkbox" id="protect" '+(s.protect?'checked':'')+'> Lock the four arrivals to their booked times</label><p>A locked patient who cannot be accommodated needs a callback. Locking keeps the time, but allows eligible transfers.</p>',btn('close','Cancel')+btn('scenario','Recalculate','primary'))
}
function showWindow(){
 const limit=capacity.latest
 const head='<p>'+names[s.plan]+' plan · Same staff, visit lengths and departure limits.</p>'
 if(limit===null){
  return modal('A faster return won’t be enough',head+'<div class="explain">Even starting at noon leaves '+capacity.missed+' unassigned. Check locked bookings, departure limits and cover eligibility.</div>',btn('close','Keep current plan')+btn('settings','Review scenario','primary'))
 }
 const diff=s.delay-limit
 const detail=diff>0?'Dr Pradeep would need to return '+diff+' minutes earlier. Confirm availability before changing the delay.':diff===0?'There is no buffer left.':'The current plan has '+(-diff)+' minutes to spare.'
 const compare=[['Expected return',s.delay,cur.scheduled],['Latest full schedule',limit,18],['One slot later',limit+15,capacity.next_fit]]
 const results=compare.map(([label,t,n])=>'<div class="line case"><span>'+label+'</span><strong>'+clock(t)+'</strong><b>'+n+'/18</b></div>').join('')
 const savedRows=capacity.recovered.map(r=>'<div class="line change"><b>#'+r.id+' '+patient(r.id).name+'</b><span>Callback → '+clock(r.start)+'</span></div>').join('')
 modal('When can all 18 fit?',head+'<div class="explain"><b>Back by '+clock(limit)+'</b><br>'+detail+'</div>'+results+(savedRows?'<h3>Recovered in this preview</h3>'+savedRows:'')+'<p>Each visit takes 15 minutes. This check keeps the current plan and adds no staff.</p>',btn('close','Keep current plan')+(diff!==0?btn('try-window','Preview '+clock(limit),'primary'):''))
}
function compare(){
  modal('Compare recovery plans','<p>Same 18 visits, '+s.delay+' minutes of delay. First available uses the same cover setting as Balanced. Original queue uses Dr Pradeep alone.</p>'+
   ['fifo','greedy','balanced','continuity','stable'].map(k=>{
    const p=plans[k];return '<div class="case"><div class="line"><b>'+names[k]+'</b><strong>'+p.scheduled+'/18 visits</strong></div><div class="track"><div style="width:'+100*p.scheduled/18+'%"></div></div><small>Avg '+mins(p.average)+' · Max '+mins(p.maximum)+' · '+p.changes+' changes · '+p.transfers+' transfers</small></div>'
   }).join('')+'<p>Delays include scheduled visits only. Callbacks count as changes. The optimiser favours fitting visits first, then accounts for arrivals, delays and transfers.</p>',
   Object.keys(descriptions).map(k=>btn('choose',names[k],s.plan===k?'primary':'secondary',k)).join(''))
}
function draft(r,l=r.lang){
  const time=clock(r.start),doctor=dr(r)
  if(r.start==null)return {en:'We need to find another slot for your visit. Please contact reception.',kn:'ನಿಮ್ಮ ಭೇಟಿಗೆ ಹೊಸ ಸಮಯ ಬೇಕಾಗಿದೆ. ದಯವಿಟ್ಟು ಸ್ವಾಗತ ವಿಭಾಗವನ್ನು ಸಂಪರ್ಕಿಸಿ.',te:'మీ సందర్శనకు మరో సమయం అవసరం. దయచేసి రిసెప్షన్‌ను సంప్రదించండి.',hi:'आपकी मुलाकात के लिए नया समय चाहिए। कृपया रिसेप्शन से संपर्क करें।'}[l]
  return {en:'Your proposed visit with '+doctor+' is at '+time+'. Please confirm with reception.',kn:'ನಿಮ್ಮ ಭೇಟಿಯ ಪ್ರಸ್ತಾವಿತ ಸಮಯ '+time+' ('+doctor+'). ದಯವಿಟ್ಟು ಸ್ವಾಗತ ವಿಭಾಗಕ್ಕೆ ದೃಢೀಕರಿಸಿ.',te:'మీ సందర్శన కోసం సూచించిన సమయం '+time+' ('+doctor+'). దయచేసి రిసెప్షన్‌కు నిర్ధారించండి.',hi:'आपकी मुलाकात का प्रस्तावित समय '+time+' ('+doctor+') है। कृपया रिसेप्शन को पुष्टि दें।'}[l]
}
function drafts(id){
  const list=id?[patient(id)]:cur.rows.filter(changed)
  modal('Message drafts','<p>Fictional contacts only. Nothing is sent. Review translations before use.</p>'+(list.map(r=>'<div class="case"><div class="line"><b>#'+r.id+' · '+r.name+'</b><select aria-label="Message language for '+r.name+'" data-lang="'+r.id+'">'+Object.keys(langs).map(k=>'<option value="'+k+'" '+(k===r.lang?'selected':'')+'>'+langs[k]+'</option>').join('')+'</select></div><p id="msg'+r.id+'">'+draft(r)+'</p>'+btn('copy',icon('copy')+' Copy','link',r.id)+'</div>').join('')||'<p>No changes to announce.</p>'))
}
function review(){
  modal(saved()?'Applied plan':'Review changes','<p>'+stateText()+'</p><div class="explain">'+cur.transfers+' transfers need agreement. '+cur.callbacks+' callbacks need staff follow-up. Applying saves this simulation in this browser only. No messages will be sent.</div>'+
   cur.rows.filter(changed).sort((a,b)=>(b.start==null)-(a.start==null)).map(r=>'<div class="line change"><b>#'+r.id+' '+r.name+'</b><span>'+clock(r.booked)+' → '+clock(r.start)+'<small>'+dr(r)+'</small></span></div>').join(''),
   btn('export',icon('download')+' CSV')+(saved()?btn('messages','View drafts','primary'):btn('apply','Apply simulation','primary')))
}
function history(){
  modal('Activity','<p>Last 20 applied simulations on this device. Restore any as a preview.</p>'+journal.map((e,i)=>'<div class="case"><div class="line"><b>'+esc(e.title)+'</b>'+btn('restore','Preview','link',i)+'</div><small>'+esc(new Date(e.date).toLocaleString())+'</small></div>').join('')+(journal.length?'':'<p>No plans applied yet.</p>'))
}
function help(){
  modal('Try the recovery desk','<p>Use only fictional data. A synthetic afternoon clinic has 18 visits. Dr Pradeep is 90 minutes late and patient 14 must leave by 3:30 PM.</p><div class="explain">Compare plans to see who gets a slot. Set a delay or select any row to change the patient’s departure deadline. Review and apply, then undo.</div><h3>Commands you can try</h3>'+['Doctor is delayed by 120 minutes','Patient 14 must leave by 4 PM','When can we fit everyone?','Lock patient 3','Explain patient 14','Use same doctor','Compare plans','Show message drafts','Undo'].map(t=>btn('example',t,'example',t)).join('')+'<p>Commands use a limited vocabulary. English supports all actions. Hindi, Kannada and Telugu support selected phrases with digits. Voice uses '+(config?'Voqalize with recording disabled':'browser speech recognition when available. Voqalize commissioning is pending')+'. Your audio may be processed remotely. Please use fictional patient numbers only.</p>')
}
function undo(){
  if(!journal.length)return notify('There is no applied plan to undo.')
  modal('Undo last plan?','<p>Remove the most recent local simulation and return to '+(journal.length>1?'the previous applied plan.':'the initial example.')+'</p>',btn('close','Cancel')+btn('rollback','Undo plan','primary'))
}
function save(list){
  try{localStorage.setItem(store,JSON.stringify(list));journal=list;return true}catch{notify('Storage unavailable. Changes were not saved.');return false}
}
function exportCSV(){
 const rows=[['Synthetic ID','Booked','Proposed','Doctor','Status','Departure limit'],...cur.rows.map(r=>[r.id,clock(r.booked),clock(r.start),dr(r),r.start==null?'Callback':String(r.start-r.booked)+' min',clock(r.deadline)])]
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([rows.map(r=>r.join(',')).join('\n')],{type:'text/csv'}));a.download='queue-rescue-simulation.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function sync(){
  if(voice?.sendUIEvent){try{voice.sendUIEvent('desk_changed',{scenario:s,revision})}catch{notify('Voice sync interrupted. Restart voice.')}}
}
async function run(scenario,command='',spoken=null,after=null,readBack=false){
  if(pending)return notify('Calculation in progress. Try again in a moment.')
  pending=true
  try{
    const res=await fetch('/api/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scenario,command,lang:lang()}),signal:AbortSignal.timeout(20000)})
    if(!res.ok)throw Error()
    const data=await res.json()
    const {action,text,patient:id}=spoken||data
    if(after&&!after())return
    close();capacity=data.window;plans=data.plans;s=data.scenario;cur=plans[s.plan]
    if(!spoken){revision++;sync()}
    $('load').hidden=true;$('workspace').hidden=false
    if(text)$('speech').textContent=text
    else $('speech').textContent=''
    if(command)$('command').value=''
    render()
    if(action==='detail'||(action==='preview'&&id))detail(id)
    else if(action==='window')showWindow()
    else if(action==='compare')compare()
    else if(action==='review')review()
    else if(action==='messages')drafts()
    else if(action==='undo')undo()
    if(command&&text&&readBack&&window.speechSynthesis){const u=new SpeechSynthesisUtterance(text);u.lang=lang()+'-IN';speechSynthesis.speak(u)}
  }catch{
    const msg='Could not calculate this plan. Check the connection and retry.'
    if(!plans){$('load').innerHTML=msg+' '+btn('reset','Retry')}else notify(msg)
  }finally{pending=false}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-do]');if(!b)return
 const {do:op,id}=b.dataset,i=Number(id)
 if(pending&&op!=='close')return
 switch(op){
 case 'close':return close()
 case 'help':return help()
 case 'settings':return settings()
 case 'scenario':if(!$('delay').reportValidity())return;return run({...s,delay:Number($('delay').value),cover:$('cover').checked,protect:$('protect').checked})
 case 'filter':filter=id;return renderRows()
 case 'choose':return run({...s,plan:id})
 case 'detail':return detail(i)
 case 'update':{
  const deadlines={...s.deadlines},locked=s.locked.filter(v=>v!==i)
  if($('fixed').checked)locked.push(i)
  if(+$('limit').value===300)delete deadlines[id];else deadlines[id]=+$('limit').value
  return run({...s,deadlines,locked})
 }
 case 'window':return showWindow()
 case 'try-window':if(capacity.latest!==null)return run({...s,delay:capacity.latest});return
 case 'compare':return compare()
 case 'draft':return drafts(i)
 case 'messages':return drafts()
 case 'copy':return navigator.clipboard.writeText($('msg'+id).textContent).then(()=>b.textContent='Copied').catch(()=>b.textContent='Select text to copy')
 case 'review':return review()
 case 'apply':if(save([{date:Date.now(),scenario:s,title:stateText()},...journal].slice(0,20))){close();render();notify('Plan applied locally. No messages sent.')}return
 case 'export':return exportCSV()
 case 'undo':return undo()
 case 'rollback':return run(journal[1]?.scenario||baseline,'',null,()=>save(journal.slice(1)))
 case 'history':return history()
 case 'restore':return run(journal[i].scenario)
 case 'reset':filter='All';$('search').value='';return run(baseline)
 case 'example':return sendCommand(id)
 }
})
$('search').oninput=renderRows
$('desk').onclick=()=>window.scrollTo({top:0,behavior:'smooth'})
dialog.onchange=e=>{const id=e.target.dataset.lang;if(id)$('msg'+id).textContent=draft(patient(+id),e.target.value)}
async function sendCommand(text){
  if(!text)return
  if(!voice?.sendText)return run(s,text)
  if(pending)return notify('Please wait for the current plan.')
  const field=$('command')
  try{
    $('speech').textContent='Waiting for Voqalize…'
    await voice.sendText(text)
    if(field.value.trim()===text)field.value=''
  }catch{$('speech').textContent='Could not send. Stop voice and retry by typing.'}
}
$('ask').onsubmit=e=>{e.preventDefault();sendCommand($('command').value.trim())}
$('language').onchange=()=>{$('prompts').innerHTML=tips[lang()].map(t=>btn('example',t,'prompt',t)).join('');$('speech').textContent=''}
$('language').onchange()

$('waves').innerHTML=Array.from({length:110},(_,i)=>{
 const x=i*3.3,h=2+Math.abs(Math.sin(i*.91)*Math.sin(i*.079+.5))*62*(.3+.7*Math.sin(i*.028))
 return '<rect x="'+x+'" y="'+(45-h/2)+'" width="1.8" rx="1" height="'+h+'" style="animation-delay:-'+(i%15)*.08+'s"/>'
}).join('')
function showVoice(mode=''){
  active=!!mode
  $('mic').innerHTML=icon(active?'square':'mic')
  $('mic').setAttribute('aria-label',active?'End voice command':'Start voice command')
  $('language').disabled=active
  $('handsfree').hidden=active||!config
  $('fallback').hidden=active||!config||!failed||!(window.SpeechRecognition||window.webkitSpeechRecognition)
  $('waves').classList.toggle('active',active)
  $('provider').textContent=mode||(config?'Tap to speak · Voqalize':'Tap to speak · Browser voice')
  icons()
}
let callNumber=0,failed=false,attempt
async function talk(enableMic=true,browserOnly=false){
 if(active){
  callNumber++;const current=voice;voice=null
  if(!current)attempt?.abort()
  showVoice();$('speech').textContent='Voice stopped.'
  if(current?.disconnect){
    try{current.disconnectBot()}catch{}
    await current.disconnect().catch(()=>{})
  }
  else current?.abort()
  return
 }
 const token=++callNumber
 attempt=new AbortController()
 const end=(message)=>{if(token!==callNumber)return;callNumber++;voice=null
   if(!browserOnly&&config&&message)failed=true
   showVoice()
   if(message||config&&!browserOnly)$('speech').textContent=message||'Voice session ended. You can still type.'}
 showVoice('Connecting…')
 $('speech').textContent='Use fictional data only. Voice may be processed remotely.'
 try{
 await checkProvider
 if(token!==callNumber)return
 if(config&&!browserOnly){
   const {startVoice}=await import('./voice.js')
   if(token!==callNumber)return
   revision=0
   const client=await startVoice({config,enableMic,signal:attempt.signal,lang:lang(),scenario:s,onPlan:p=>{
    if(token!==callNumber)return
    if(p.revision!==revision||pending){sync();notify('The plan changed. Repeat that command.');return}
    run(p.scenario,'',p)
   },onEnd:end,onReady:()=>{if(token===callNumber)showVoice(enableMic?'Listening · Voqalize':'Type to talk · Voqalize')}})
   if(token!==callNumber||!active){await client.disconnect();return}
   failed=false;voice=client;sync();$('speech').textContent=enableMic?'Speak or type a command.':'Mic off. Type a command or choose an example.'
 }else{
   const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition
   if(!Recognition)return end('Browser speech unavailable. Type or select a command below.')
   const rec=new Recognition();voice=rec;rec.lang=lang()+'-IN'
   rec.onstart=()=>{if(token===callNumber)showVoice('Listening · Browser voice')}
   const deadline=setTimeout(()=>{if(voice===rec){rec.abort();end("No input detected. Please type a command.")}},12000)
   rec.onresult=e=>{if(token!==callNumber)return;const t=e.results[0][0].transcript;$('command').value=t;run(s,t,null,null,true)}
   rec.onerror=()=>end('Could not hear that. Check microphone access or type below.')
   rec.onend=()=>{clearTimeout(deadline);if(voice===rec)end()}
   rec.start()
 }
 }catch(e){
   const why=/^Voqalize returned [0-9]{3}|^Voice connection timed out$/.test(e.message)?e.message:'Voice unavailable. Check your connection'+(enableMic?' or microphone':'')
   end(why+'. You can still type below.')
 }
}
$('mic').onclick=()=>talk()
$('fallback').onclick=()=>talk(true,true)
$('handsfree').onclick=()=>talk(false)
showVoice()
const checkProvider=fetch('/api/health',{signal:AbortSignal.timeout(12000)}).then(r=>r.json()).then(d=>{config=d.voice;if(!active)showVoice()}).catch(()=>{})
run(s)
