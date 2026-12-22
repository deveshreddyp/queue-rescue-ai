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
 const page=await browser.newPage({viewport:{width:1400,height:960}})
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
   stage='WebRTC + bot-ready'
   await page.click('#mic')
   await page.waitForFunction(()=>document.querySelector('#provider').textContent.includes('Listening · Voqalize')||!!document.querySelector('#speech').textContent.match(/unavailable|returned|time[d] out|failed|ended/i),null,{timeout:45000})
   assert.match(await page.innerText('#provider'),/Listening · Voqalize/)
   console.log('Bot ready')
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
   stage='comparison'
   await page.click('[data-id="Compare plans"]')
   await page.waitForSelector('dialog[open]',{timeout:9000})
   console.log('Second turn opened comparison')
   await page.click('[data-do="close"]')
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
