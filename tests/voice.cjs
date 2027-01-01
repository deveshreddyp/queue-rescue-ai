// A simulated answering peer exercises the installed SDK, with no credentials or hosted calls.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']})
 try{
  for(const mic of [false,true]){
   const p=await browser.newPage()
   p.setDefaultTimeout(15000)
   p.on('pageerror',e=>console.error(e))
   p.on('console',e=>{if(e.type()==='error'||/ICE Con|answer|gathering|datachannel/i.test(e.text()))console.log(e.text().slice(0,165))})
   let checks=0,dials=0
   await p.route('**/api/health',r=>{
     // Discovery succeeds. The first intentional call then hits a cold worker.
     if(++checks===2)return r.fulfill({status:503,body:'starting'})
     return r.fulfill({json:{status:'ok',synthetic:true,voice:{agent:'test',key:'pk_live_local'}}})
   })
   await p.route('https://signal.voqalize.com/**',r=>{
    dials++
    const opts=r.request().postDataJSON()
    assert.equal(opts.config.record,false)
    return r.fulfill({json:{webrtc_request_params:{endpoint:'http://127.0.0.1:8100/test-offer',headers:{Authorization:'Bearer test'}}}})
   })
   await p.route('**/test-offer',r=>r.fulfill({json:{type:'answer',sdp:'fixture',pc_id:'test'}}))
   await p.goto('http://127.0.0.1:8100')
   await p.waitForSelector('#rows .row')
   await p.waitForFunction(()=>document.querySelector('#provider').textContent.includes('Voqalize'))
   await p.evaluate(()=>{
    window.turns=[]
    const AudioBase=window.Audio
    window.Audio=class extends AudioBase{constructor(){super();window.player=this}}
    const context=new AudioContext(),tone=context.createOscillator(),sink=context.createMediaStreamDestination()
    tone.connect(sink);tone.start()
    // Simulate only the peer and media path. Pipecat and Voqalize run unmodified.
    class Channel extends EventTarget{
     readyState='connecting'
     close(){this.readyState='closed';this.dispatchEvent(new Event('close'))}
     send(data){
      if(!data.startsWith('{'))return
      const msg=JSON.parse(data)
      const reply=(type,data)=>setTimeout(()=>this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({type,data,label:'rtvi-ai',id:'fixture'})})),10)
      window.turns.push(msg.type)
      if(msg.type==='client-ready')reply('bot-ready',{version:'2.4.0'})
      if(msg.type==='send-text')reply('ui-command',{command:'show_plan',payload:{revision:0,scenario:{delay:120},action:'preview',text:'Sample turn.'}})
     }
    }
    window.RTCPeerConnection=class extends RTCPeerConnection{
     get iceGatheringState(){return 'complete'}
     createDataChannel(){return this.fixture=new Channel()}
     async setRemoteDescription(){
      await context.resume()
      const track=sink.stream.getAudioTracks()[0]
      this.dispatchEvent(Object.assign(new Event('track'),{track,transceiver:{mid:'0'}}))
      track.dispatchEvent(new Event('unmute'))
      this.fixture.readyState='open'
      this.fixture.dispatchEvent(new Event('open'))
     }
     async setLocalDescription(desc){this.fixtureOffer=desc}
     get localDescription(){return this.fixtureOffer}
    }
   })
   await p.click(mic?'#mic':'#handsfree')
   try{
    await p.waitForFunction(()=>/Listening|Type to talk/.test(document.querySelector('#provider').textContent))
    assert.equal(checks,3)
    assert.equal(dials,1)
    await p.click('[data-id="120 min delay"]')
    await p.waitForFunction(()=>document.querySelector('#speech').textContent==='Sample turn.')
    assert.equal(await p.inputValue('#command'),'')
    assert.match(await p.innerText('#incident'),/120 min/)
    await p.waitForFunction(()=>window.player?.currentTime>0)
    assert.ok((await p.evaluate(()=>turns)).includes('ui-event'))
    await p.click('#mic')
    await p.waitForSelector('#handsfree')
    console.log('Simulated peer audio, typed turn, screen update, sync and hangup passed. Simulated mic:',mic)
   }catch(e){console.log(await p.evaluate(()=>[turns,document.querySelector('#speech').textContent,window.player?.currentTime]));throw e}
   // Hold the service response so a tester can deliberately abandon voice
   // and retry the same command in the direct planner. No second call.
   let release
   const hold=new Promise(resolve=>release=resolve)
   await p.route('https://signal.voqalize.com/**',async r=>{
     await hold
     await r.abort().catch(()=>{})
   })
   await p.click('#handsfree')
   await p.waitForSelector('#useText:visible')
   await p.fill('#command','60 min delay')
   await p.press('#command','Enter')
   await p.waitForFunction(()=>document.querySelector('#speech').textContent.includes('Voice is connecting'))
   assert.match(await p.innerText('#incident'),/120 min/)
   await p.click('#useText')
   release()
   assert.equal(await p.inputValue('#command'),'60 min delay')
   await p.press('#command','Enter')
   await p.waitForFunction(()=>document.querySelector('#incident').textContent.includes('60 min'))
   console.log('Explicit text fallback preserved the unprocessed command.')
   await p.route('https://signal.voqalize.com/**',r=>r.fulfill({status:400,json:{error:{code:'invalid_config'}}}))
   await p.evaluate(()=>{
    window.SpeechRecognition=class {
     start(){
      this.onstart()
      this.onresult({results:[[{transcript:'75 min'}]]})
      this.onend()
     }
    }
   })
   await p.click('#handsfree')
   await p.waitForSelector('#fallback')
   assert.match(await p.innerText('#speech'),/invalid_config/)
   await p.click('#fallback')
   await p.waitForFunction(()=>document.querySelector('#incident').textContent.includes('75 min'))
   console.log('Provider error and opt-in fallback with simulated transcript passed')
   await p.close()
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
