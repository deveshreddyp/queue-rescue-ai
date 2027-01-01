// Browser regression for cold voice starts. No hosted calls, microphone or credentials.
// Run against the local QueueRescue server: node tests/voice_preflight.cjs
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base='http://127.0.0.1:8100'
const signalUrl='https://signal.voqalize.com/api/v1/sessions.connect'
const ready=(agent='test',key='pk_live_local')=>({status:'ok',synthetic:true,voice:{agent,key}})

async function runCase(browser,label,responses,test){
  const page=await browser.newPage({serviceWorkers:'block'})
  page.setDefaultTimeout(10000)
  const errors=[],calls=[]
  let checks=0
  page.on('pageerror',e=>errors.push(e.message))
  // Deny every external request, including unrecognised SDK endpoints.
  await page.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url())
    if(url.origin===base){
      if(url.pathname!=='/api/health')return route.continue()
      const response=responses[checks++]
      if(response===undefined)errors.push('Unexpected health request '+checks)
      if(!response||response===503)return route.fulfill({status:503,json:{status:'sleeping'}})
      return route.fulfill({json:response})
    }
    if(url.href===signalUrl&&req.method()==='POST'){
      const body=req.postDataJSON()
      calls.push({agent:body.agent_id,auth:req.headers().authorization,record:body.config?.record})
      // End at the signal boundary. A real peer and media are unnecessary here.
      return route.fulfill({status:400,json:{error:{code:'invalid_config'}}})
    }
    errors.push('Blocked external request to '+url.origin)
    return route.abort()
  })
  await page.addInitScript(()=>{
    window.speechStarts=0
    window.SpeechRecognition=window.webkitSpeechRecognition=class {
      start(){window.speechStarts++}
      abort(){}
    }
    // Hold a received response before the app consumes it. Even if the user
    // cancels, this late result is delivered, exercising the stale-result guard.
    const original=window.fetch.bind(window)
    window.historyOfChecks=[]
    window.fetch=async (input,opts)=>{
      const path=new URL(input.url||input,location.href).pathname
      if(path==='/api/v1/sessions.connect')window.historyOfChecks.push('signal')
      let result=await original(input,opts)
      if(path==='/api/health'){
        if(window.holdReady&&result.ok){
          window.holdReady=false
          result=new Response(await result.text(),{status:result.status,headers:result.headers})
          await new Promise(resolve=>{window.releaseReady=resolve})
          window.releaseReady=null
        }
        window.historyOfChecks.push(result.status)
      }
      return result
    }
  })
  const trace=()=>page.evaluate(()=>window.historyOfChecks)
  const hold=async button=>{
    await page.evaluate(()=>{window.holdReady=true})
    await page.click(button)
    await page.waitForFunction(()=>!!window.releaseReady)
    await page.waitForSelector('#useText:visible')
  }
  const release=()=>page.evaluate(()=>window.releaseReady())
  const idle=()=>page.waitForSelector('#useText',{state:'hidden'})
  const signalFailed=async()=>{
    await idle()
    assert.match(await page.innerText('#speech'),/invalid_config/)
  }
  try{
    await page.goto(base)
    await page.waitForSelector('#rows .row')
    await page.waitForFunction(()=>window.historyOfChecks.length>0)
    if(responses[0]!==503)await page.waitForSelector('#handsfree:visible')
    assert.deepEqual(await trace(),[responses[0]===503?503:200])
    assert.equal(calls.length,0)
    await test({page,calls,trace,hold,release,idle,signalFailed})
    assert.equal(checks,responses.length,'Wrong number of health checks')
    assert.equal(await page.evaluate(()=>window.speechStarts),0,'Browser speech must be opt-in')
    assert.deepEqual(errors,[])
    console.log('Passed:',label)
  }finally{await page.close()}
}

;(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',
    args:['--no-sandbox','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']})
  try{
    const fresh=ready('fresh','pk_live_fresh')
    const expected={agent:'fresh',auth:'Bearer pk_live_fresh',record:false}
    await runCase(browser,'503 retry, refreshed credentials and fresh checks on consecutive starts',
      [ready(),503,fresh,ready()],async({calls,hold,release,trace,signalFailed})=>{
        await hold('#handsfree')
        assert.deepEqual(await trace(),[200,503])
        assert.equal(calls.length,0)
        await release()
        await signalFailed()
        assert.deepEqual(calls,[expected])
        await hold('#mic')
        assert.deepEqual(await trace(),[200,503,200,'signal'])
        assert.equal(calls.length,1)
        await release()
        await signalFailed()
        assert.deepEqual(calls,[expected,{agent:'test',auth:'Bearer pk_live_local',record:false}])
      })
    await runCase(browser,'exhausted readiness retries leave the text planner usable',
      [ready(),503,503],async({page,calls,trace,idle})=>{
        await page.click('#mic')
        await idle()
        assert.deepEqual(await trace(),[200,503,503])
        assert.equal(calls.length,0)
        await page.fill('#command','60 min delay')
        await page.press('#command','Enter')
        await page.waitForFunction(()=>document.querySelector('#incident').textContent.includes('60 min'))
      })
    await runCase(browser,'cancelled readiness cannot dial or override a newer attempt',
      [ready(),ready('stale','pk_live_stale'),fresh],async({page,calls,hold,release,idle,trace,signalFailed})=>{
        await hold('#mic')
        await page.click('#useText')
        await idle()
        await page.click('#handsfree')
        await signalFailed()
        await release()
        await page.waitForFunction(()=>!window.releaseReady)
        await idle()
        assert.deepEqual(await trace(),[200,200,'signal',200])
        assert.deepEqual(calls,[expected])
        assert.match(await page.innerText('#speech'),/invalid_config/)
      })
    await runCase(browser,'lost configuration in mic-off mode never switches on the microphone',
      [ready(),{...ready(),voice:null}],async({page,calls,trace,idle})=>{
        await page.click('#handsfree')
        await idle()
        assert.deepEqual(await trace(),[200,200])
        assert.equal(calls.length,0)
        assert.match(await page.innerText('#speech'),/Voqalize unavailable/)
      })
    await runCase(browser,'failed boot recovers on explicit start without automatic speech',
      [503,fresh],async({calls,hold,release,trace,signalFailed})=>{
        await hold('#mic')
        assert.deepEqual(await trace(),[503])
        assert.equal(calls.length,0)
        await release()
        await signalFailed()
        assert.deepEqual(calls,[expected])
      })
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
