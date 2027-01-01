// Offline tests for the production client lifecycle, with SDK boundaries mocked.
// Run: node --experimental-vm-modules --test tests/voice_lifecycle.test.mjs
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import assert from 'node:assert/strict'
import test from 'node:test'

const source=readFileSync(new URL('../src/voice.js',import.meta.url),'utf8')
async function setup({mode='ready',status=200,providerCode,networkError}={}){
  const log={disconnect:0,hangup:0,detach:0,healthStop:0,ready:0,ends:[],plans:[],notices:[],timers:new Map()}
  let callbacks,health,sequence=0
  class Client{
    constructor(options){callbacks=options.callbacks;assert.equal(options.enableCam,false)}
    async connect(params){
      assert.ok(params.webrtc_request_params.headers instanceof Headers)
      if(mode==='ready')callbacks.onBotReady()
      if(mode==='drop')callbacks.onDisconnected()
      if(mode==='error')callbacks.onError()
      if(mode==='hang')return new Promise(()=>{})
      if(mode==='readyButTransportHangs'){callbacks.onBotReady();return new Promise(()=>{})}
    }
    disconnectBot(){log.hangup++}
    async disconnect(){log.disconnect++;callbacks.onDisconnected()}
  }
  class Manager{
    bindOutputElement(){return ()=>log.detach++}
    onCallHealthChanged(fn){health=fn;return ()=>log.healthStop++}
  }
  class Audio{
    pause(){}
    async play(){}
  }
  const timers=(fn,ms)=>{const id=++sequence;log.timers.set(id,{fn,ms});return id}
  const context=vm.createContext({
    Headers, AbortSignal, Audio, MediaStream:class{}, console,
    fetch:async(_url,request)=>{
      const body=JSON.parse(request.body)
      assert.equal(body.config.record,false)
      if(networkError)throw networkError
      return {ok:status===200,status,json:async()=> status===200?
        {webrtc_request_params:{endpoint:'https://example.invalid/webrtc',headers:{Authorization:'Bearer fake'}}}:
        {error:{code:providerCode,message:'sk_REDACT_ME'},info:'pk_REDACT_ME'}}
    },
    setTimeout:timers,clearTimeout:id=>log.timers.delete(id)
  })
  const sdk=new vm.SyntheticModule(['PipecatClient'],function(){this.setExport('PipecatClient',Client)},{context})
  const transport=new vm.SyntheticModule(['VoqalizeMediaManager','createVoqalizeTransport'],function(){
    this.setExport('VoqalizeMediaManager',Manager)
    this.setExport('createVoqalizeTransport',opts=>opts)
  },{context})
  const mod=new vm.SourceTextModule(source,{context})
  await mod.link(spec=>spec==='@pipecat-ai/client-js'?sdk:transport)
  await mod.evaluate()
  const controller=new AbortController()
  const start=()=>mod.namespace.startVoice({
    config:{key:'pk_live_fake',agent:'fake'},enableMic:false,lang:'en',scenario:{delay:120},focus:null,
    signal:controller.signal,onReady:()=>log.ready++,onEnd:s=>log.ends.push(s),
    onPlan:p=>log.plans.push(p),onNotice:s=>log.notices.push(s)
  })
  const drain=()=>new Promise(resolve=>setImmediate(resolve))
  return {log,controller,start,drain,get callbacks(){return callbacks},get health(){return health}}
}

test('requires both transport and bot-ready, then cleans up exactly once',async()=>{
  const h=await setup()
  const client=await h.start()
  assert.ok(client)
  assert.equal(h.log.ready,1)
  assert.equal(h.log.timers.size,0)
  h.callbacks.onUICommand({command:'show_plan',payload:{delay:120}})
  assert.deepEqual(h.log.plans,[{delay:120}])
  h.health({connection:{state:'connected',uplink:'poor',downlink:'good'}})
  assert.match(h.log.notices.at(-1),/Weak voice/)
  h.health({connection:{state:'reconnecting'}})
  assert.match(h.log.notices.at(-1),/reconnecting/)
  h.health({connection:{state:'connected',uplink:'good',downlink:'good'}})
  assert.equal(h.log.notices.at(-1),'')
  h.callbacks.onError()
  h.callbacks.onDisconnected()
  h.callbacks.onUICommand({command:'show_plan',payload:{delay:0}})
  assert.equal(h.log.ends.length,1)
  assert.equal(h.log.detach,1)
  assert.equal(h.log.healthStop,1)
  assert.equal(h.log.disconnect,1)
  assert.equal(h.log.plans.length,1)
})

for(const mode of ['drop','error']){
  test('fails immediately on '+mode+' before bot-ready',async()=>{
    const h=await setup({mode})
    await assert.rejects(h.start(),/ended before it was ready|session failed/)
    assert.equal(h.log.ready,0)
    assert.equal(h.log.detach,1)
    assert.equal(h.log.disconnect,1)
    assert.equal(h.log.timers.size,0)
  })
}
for(const mode of ['hang','readyButTransportHangs','missingBotReady']){
  test('connection timeout cleans up '+mode,async()=>{
    const h=await setup({mode})
    const result=h.start()
    const rejects=assert.rejects(result,/connection timed out/)
    await h.drain()
    assert.equal(h.log.ready,0)
    const timeout=[...h.log.timers.values()].find(x=>x.ms===25000)
    assert.ok(timeout)
    timeout.fn()
    await rejects
    assert.equal(h.log.detach,1)
    assert.equal(h.log.disconnect,1)
    assert.equal(h.log.timers.size,0)
  })
}
test('user switches to text while connecting',async()=>{
  const h=await setup({mode:'hang'})
  const result=h.start()
  const rejects=assert.rejects(result,/connection cancelled/)
  await h.drain()
  h.controller.abort()
  await rejects
  assert.equal(h.log.ready,0)
  assert.equal(h.log.ends.length,0)
  assert.equal(h.log.detach,1)
  assert.equal(h.log.disconnect,1)
})
test('free-plan concurrency failure has a safe, understandable error',async()=>{
  const h=await setup({status:429,providerCode:'concurrency_limit'})
  await assert.rejects(h.start(),error=>{
    assert.match(error.message,/Another call is active/)
    assert.doesNotMatch(error.message,/REDACT_ME/)
    return true
  })
  assert.equal(h.log.ready,0)
})
test('unknown provider error cannot leak its response',async()=>{
  const h=await setup({status:400,providerCode:'sk_SHOULD_NOT_EXPOSE'})
  await assert.rejects(h.start(),e=>e.message==='Voqalize returned 400')
})
test('signaling timeout is distinct from media timeout',async()=>{
  const h=await setup({networkError:new DOMException('private network detail','TimeoutError')})
  await assert.rejects(h.start(),e=>e.message==='Voice session request timed out')
})
test('a cancellation before dialing never starts a session',async()=>{
  const h=await setup()
  h.controller.abort()
  await assert.rejects(h.start(),{name:'AbortError'})
  assert.equal(h.log.ready,0)
  assert.equal(h.callbacks,undefined)
})
test('an unreachable voice server gives a safe, actionable error',async()=>{
  const h=await setup({status:503,providerCode:'brain_unreachable'})
  await assert.rejects(h.start(),e=>e.message==='Voqalize returned 503 · brain_unreachable · The voice server could not be reached. Tap to retry.')
})
