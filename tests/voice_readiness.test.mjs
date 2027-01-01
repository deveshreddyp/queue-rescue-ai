import test from 'node:test'
import assert from 'node:assert/strict'
import {readVoiceConfig,VoiceNotReady} from '../src/voiceReadiness.js'

const voice={agent:'test',key:'pk_live_local'}
const ready={status:'ok',synthetic:true,voice}
function fixture(t,...responses){
  return t.mock.method(globalThis,'fetch',async(url,options)=>{
    assert.equal(url,'/api/health')
    assert.equal(options.cache,'no-store')
    assert.equal(options.redirect,'error')
    assert.ok(options.signal instanceof AbortSignal)
    const next=responses.shift()
    if(next instanceof Error)throw next
    if(next instanceof Response)return next
    return Response.json(next)
  })
}

test('discovery is a single read, even on a transient failure',async t=>{
  const req=fixture(t,new Response(null,{status:503}))
  await assert.rejects(readVoiceConfig(new AbortController().signal),VoiceNotReady)
  assert.equal(req.mock.callCount(),1)
})
test('only explicit null allows a browser-only installation',async t=>{
  fixture(t,{...ready,voice:null})
  assert.equal(await readVoiceConfig(new AbortController().signal),null)
})
test('invalid responses and permanent or rate-limit failures never retry',async t=>{
  const invalid=[...[401,403,404,429].map(status=>new Response('private',{status})),
    new Response('private'),{},null,{...ready,status:'starting'},{...ready,synthetic:false},
    {...ready,voice:{agent:'',key:'pk_live_local'}},{...ready,voice:{agent:'test',key:'sk_private'}}]
  const req=fixture(t,...invalid)
  for(const _ of invalid){
    await assert.rejects(readVoiceConfig(new AbortController().signal,{retry:true}),
      e=>e instanceof VoiceNotReady&&!e.message.includes('private'))
  }
  assert.equal(req.mock.callCount(),invalid.length)
})
for(const error of [new TypeError('network'),new DOMException('slow','TimeoutError')]){
  test(error.name+' on start retries the read once',async t=>{
    const req=fixture(t,error,ready)
    const result=await readVoiceConfig(new AbortController().signal,{retry:true})
    assert.deepEqual(result,voice)
    assert.equal(req.mock.callCount(),2)
  })
}
test('cancelling during the retry delay prevents another request',async t=>{
  const c=new AbortController()
  const req=fixture(t,new Response(null,{status:502}),ready)
  const result=readVoiceConfig(c.signal,{retry:true,onRetry:()=>queueMicrotask(()=>c.abort())})
  await assert.rejects(result,{name:'AbortError'})
  assert.equal(req.mock.callCount(),1)
})
