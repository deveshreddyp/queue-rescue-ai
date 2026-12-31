// Manual production smoke test. Uses one hosted call and only synthetic inputs.
// Run with a supported Chromium and TEST_WAV pointing at a 48k mono PCM wave.
// The test recording should start with six seconds of silence, then say
// "Doctor is delayed by two hours", followed by at least 40 seconds of silence.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const fs=require('node:fs')
;(async()=>{
 const wav=path.resolve(process.env.TEST_WAV||'test-command.wav')
 assert.ok(fs.existsSync(wav),'Set TEST_WAV to a synthetic command recording')
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,
  args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream',
        '--use-file-for-fake-audio-capture='+wav+'%noloop']})
 const capture=process.env.DEMO==='yes'
 if(capture)fs.mkdirSync('capture',{recursive:true})
 const page=await browser.newPage({viewport:{width:1400,height:960},deviceScaleFactor:capture?1.5:1})
 const shot=async id=>{
   if(!capture)return
   await page.evaluate(()=>document.fonts.ready)
   await page.screenshot({path:'capture/'+id+'.png'})
 }
 const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
 let stage='boot'
 // Only log fixed state labels. Never log signal headers or negotiation data.
 page.on('response',r=>{
   if(r.url().includes('sessions.connect'))console.log('Session response',r.status())
   if(r.url().includes('/webrtc'))console.log('WebRTC response',r.status())
 })
 page.on('console',e=>{
   const status=e.text().match(/ICE Connection State: (disconnected|connected|checking|closed|failed|completed)/i)
   if(status)console.log('Media state',status[1])
 })
 try{
   await page.addInitScript(()=>{
     const Base=window.Audio
     window.Audio=class extends Base {
       constructor(){super();window.testPlayer=this}
     }
     const RTC=window.RTCPeerConnection
     window.RTCPeerConnection=class extends RTC {
       constructor(...args){super(...args);window.testPeer=this}
     }
   })
   await page.goto('https://queue-rescue-ai.vercel.app/',{waitUntil:'domcontentloaded'})
   await page.waitForSelector('#rows .row')
   await page.waitForSelector('#handsfree')
   await page.waitForSelector('#capacity')
   await shot('start')
   if(capture){
     await page.locator('[data-do="compare"]').click()
     await shot('before')
     await page.click('[data-do="close"]')
   }
   stage='WebRTC + bot-ready'
   await page.click('#mic')
   await page.waitForFunction(()=>document.querySelector('#provider').textContent.includes('Listening · Voqalize')||!!document.querySelector('#speech').textContent.match(/unavailable|returned|time[d] out|failed|ended/i),null,{timeout:45000})
   assert.match(await page.innerText('#provider'),/Listening · Voqalize/)
   console.log('Bot ready')
   if(capture){
     await page.waitForFunction(()=>window.testPlayer?.srcObject,null,{timeout:4500})
     await page.evaluate(()=>{
       const recorder=window.testAudio=new MediaRecorder(window.testPlayer.srcObject,{mimeType:'audio/webm;codecs=opus'})
       const frames=[]
       window.recorded=new Promise(resolve=>{
         recorder.ondataavailable=e=>frames.push(e.data)
         recorder.onstop=()=>{
          const reader=new FileReader()
          reader.onload=()=>resolve(reader.result.split(',')[1])
          reader.readAsDataURL(new Blob(frames))
         }
       })
       recorder.start()
     })
     await shot('listening')
   }
   stage='synthetic speech to schedule'
   const recognized=await page.waitForFunction(()=>document.querySelector('#incident').textContent.includes('120 min'),null,{timeout:20000}).then(()=>true,()=>false)
   console.log('Audio command changed the schedule:',recognized)
   if(!recognized){
     stage='typed Voqalize turn'
     await page.click('[data-id="120 min delay"]')
     await page.waitForFunction(()=>document.querySelector('#incident').textContent.includes('120 min'),null,{timeout:9000})
   }
   assert.match(await page.innerText('#speech'),/17 visits fit/)
   console.log('Schedule action confirmed from agent')
   stage='remote speech playback'
   await page.waitForFunction(async()=>{
     const pc=window.testPeer,audio=window.testPlayer
     if(!pc||!audio||audio.paused||audio.currentTime<0.5)return false
     const stats=await pc.getStats()
     return [...stats.values()].some(s=>s.type==='inbound-rtp'&&s.kind==='audio'&&s.totalAudioEnergy>0)
   },null,{timeout:9000})
   console.log('Decoded remote audio with nonzero energy and active playback')
   await shot('delay')
   if(capture)await pause(5100)
   stage='callback context'
   const typedTurn=async(text,expected)=>{
     assert.match(await page.innerText('#provider'),/Listening · Voqalize/)
     await page.fill('#command',text)
     await page.press('#command','Enter')
     await page.waitForFunction(needle=>document.querySelector('#speech').textContent.includes(needle),expected,{timeout:12000})
     assert.match(await page.innerText('#provider'),/Listening · Voqalize/)
     await pause(650)
   }
   await typedTurn('Who needs a callback?', 'Callback: Patient 5')
   await typedTurn('Why?', 'eligible slots')
   await page.waitForSelector('#limit',{timeout:5000})
   assert.match(await page.innerText('dialog'),/#5/)
   await page.click('[data-do="close"]')
   console.log('Follow-up identified the same patient over Voqalize')
   stage='fixed-return cover search'
   await typedTurn('Find extra cover','12:30 PM')
   assert.match(await page.innerText('dialog'),/12:30–12:45 PM/)
   await shot('cover')
   await page.click('[data-do="close"]')
   await typedTurn('Try later', '1:00 PM')
   assert.match(await page.innerText('dialog'),/1:00–1:15 PM/)
   assert.match(await page.innerText('#incident'),/5 cover slots/)
   await shot('later')
   await page.click('[data-do="close"]')
   console.log('Negotiated 12:30 to 1:00 PM with no silent changes to staffing')
   stage='find latest return'
   await page.click('[data-id="Fit everyone"]')
   await page.waitForSelector('[data-do="try-window"]',{timeout:9000})
   assert.match(await page.innerText('dialog'),/1:45 PM/)
   console.log('Agent found the last return time that fits all visits')
   await shot('window')
   if(capture){
     await pause(7000)
     const bytes=await page.evaluate(()=>{window.testAudio.stop();return window.recorded})
     fs.writeFileSync('capture/synthetic-reply.webm',Buffer.from(bytes,'base64'))
   }
   await page.click('[data-do="try-window"]')
   await page.waitForFunction(()=>document.querySelector('#incident').textContent.includes('105 min'))
   await shot('preview')
   stage='comparison'
   await page.click('[data-id="Compare plans"]')
   await page.waitForSelector('dialog[open]',{timeout:9000})
   assert.match(await page.innerText('dialog'),/105 minutes/)
   console.log('Agent comparison used updated manual preview')
   await shot('compare')
   await page.click('[data-do="close"]')
   if(capture){
     await page.click('#mic')
     await page.fill('#command','Explain patient 14')
     await page.press('#command','Enter')
     await page.waitForSelector('#limit')
     await shot('detail')
     await page.click('[data-do="close"]')
     await page.click('#review')
     await shot('review')
     await page.click('[data-do="apply"]')
     await page.click('[data-do="messages"]')
     await page.selectOption('[data-lang="1"]','te')
     await shot('draft')
   }
   stage='speech recognition'
   assert.ok(recognized)
   console.log('Hosted test passed')
 }catch(error){if(stage==='boot')console.error(error.message.slice(0,180))
   const speech=await page.locator('#speech').textContent({timeout:2000}).catch(()=>'')
   const status=speech.match(/Voqalize returned \d{3}|Voice connection timed out|Voice session failed|Voice unavailable|Voice session ended/)
   console.error('Test stopped at',stage,status?.[0]||'')
   process.exitCode=1
 }finally{
   if(await page.locator('#mic[aria-label="End voice command"]').count())await page.click('#mic',{timeout:3000}).catch(()=>{})
   await browser.close()
 }
})().catch(()=>{console.error('Browser could not start or stop');process.exitCode=1})

