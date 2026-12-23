import evidence from './evidence.json'

export const clock=t=>t==null?'Call back':(Math.floor(t/60)||12)+':'+String(t%60).padStart(2,'0')+' PM'
const axis=['12 PM','1 PM','2 PM','3 PM','4 PM','5 PM']
const segment=t=>clock(t).replace(' PM','')+'–'+clock(t+15)
const joinTimes=items=>items.map(segment).join(', ')
const doctor=(d,t)=>d==null?'Callback':clock(t)+' · '+(d?'Meera':'Pradeep')
const fiveSlots=[15,45,75,120,180]

function timeline(s,slots){
  function track(id){
    const description=['Dr Pradeep','Dr Meera'][id]
    const items=Array.from({length:20},(_,i)=>{
      const t=i*15
      const status=id===0?(t>=s.delay?'available':'off'):
        (s.extra.includes(t)||fiveSlots.includes(t))?'available':slots.includes(t)?'requested':'off'
      return '<i class="'+status+'" title="'+description+' · '+segment(t)+' · '+status+'"></i>'
    })
    return '<div class="strip" aria-hidden="true">'+items.join('')+'</div>'
  }
  return '<div class="timeline"><div class="line">'+axis.map(t=>'<span>'+t+'</span>').join('')+'</div><b>Dr Pradeep</b>'+track(0)+'<b>Dr Meera</b>'+track(1)+
    '<div class="legend"><span>Available</span><span>Requested</span><span>Unavailable</span></div></div>'
}

export function proposal(s,cur,offer) {
  const counts='<div class="outcome"><div><small>Current plan</small><b>'+cur.scheduled+' / 18</b></div><span>→</span><div><small>With cover</small><b>'+offer.scheduled+' / 18</b></div><div><small>Extra time</small><b>+'+offer.slots.length*15+' min</b></div></div>'
  const diff=offer.changes.map(c=>'<div class="line change"><b>#'+c.id+' · '+cur.rows[c.id-1].name+'</b><span>'+doctor(c.doctor,c.after)+'<small>Was '+doctor(c.was,c.before)+'</small></span></div>').join('')
  return '<p>Dr Pradeep returns at '+clock(s.delay)+'. Patient limits and existing cover stay fixed.</p>'+
    (offer.slots.length?counts+'<div class="explain"><strong>Ask Dr Meera for '+joinTimes(offer.slots)+'</strong><br>'+
    'Each extra slot can save at most one visit. This plan saves one per slot, so fewer slots cannot reach this count.</div>'+
    timeline(s,offer.slots)+
    (offer.displaced.length?'<p class="warning">New callbacks for '+offer.displaced.map(i=>'#'+i).join(', ')+'. Review the trade-off before applying.</p>':'')+
    '<h3>'+offer.changes.length+' affected · '+offer.callbacks+' callbacks left</h3>'+diff+
    '<p>The request is hypothetical. Previewing changes the simulation only.</p>':
    '<div class="explain">'+offer.reason+'</div>')
}

export function evidencePanel(){
  const e=evidence, n=x=>x.toLocaleString('en-US')
  return '<p>We replayed '+n(e.shifts)+' synthetic shifts, each with 18 appointments, varying delays, deadlines, transfer refusals and locks. Both schedulers had the same staffing.</p>'+
    '<div class="impact"><strong>+'+n(e.balanced-e.firstAvailable)+'</strong><div>additional visits scheduled<small>Across '+n(e.requests)+' requests · simulation only</small></div></div>'+
    [['First available',e.firstAvailable],['Balanced',e.balanced]].map(([name,value])=>'<div class="case"><div class="line"><b>'+name+'</b><strong>'+n(value)+'</strong></div><div class="track"><div style="width:'+100*value/e.requests+'%"></div></div></div>').join('')+
    '<p>Balanced fit more visits in '+e.more+' shifts, tied in '+e.ties+' and fit fewer in '+e.fewer+'. An independent matching algorithm checked the maximum visit count for each shift.</p>'+
    '<h3>What if extra cover is available?</h3><p>Allowing a second doctor to offer extra time improved '+e.improvedWithCover+' shifts. In '+e.fullRescues+' of them all 18 visits then fit. This requires extra staffing.</p>'+
    '<p>Fixed visit lengths and synthetic constraints limit what these tests can tell us about a real clinic. No patient outcomes or staff time savings were measured.</p>'+
    '<a class="source" href="https://github.com/deveshreddyp/queue-rescue-ai/blob/main/tests/evidence.py" target="_blank" rel="noopener noreferrer">Reproduce the benchmark on GitHub ↗</a>'
}

// Calendar export is offline, deliberately tentative, with synthetic IDs only.
export function calendar(rows,date) {
  const day=date.replaceAll('-','')
  if(!/^\d{8}$/.test(day)||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date)throw Error('Invalid date')
  const stamp=new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d+Z$/,'Z')
  const at=t=>day+'T'+String(Math.floor((390+t)/60)).padStart(2,'0')+String((390+t)%60).padStart(2,'0')+'00Z'
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//QueueRescue AI//Training//EN','CALSCALE:GREGORIAN']
  rows.filter(r=>r.start!==null).forEach(r=>lines.push(
    'BEGIN:VEVENT','UID:qr-'+day+'-'+r.id+'@simulation.invalid','DTSTAMP:'+stamp,
    'DTSTART:'+at(r.start),'DTEND:'+at(r.start+15),
    'SUMMARY:[SIMULATION] #'+r.id+' / '+(r.doctor?'Cover':'Primary'),
    'STATUS:TENTATIVE','TRANSP:TRANSPARENT','END:VEVENT'))
  return [...lines,'END:VCALENDAR',''].join('\r\n')
}
