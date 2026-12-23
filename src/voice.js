import {PipecatClient} from '@pipecat-ai/client-js'
import {VoqalizeMediaManager,createVoqalizeTransport} from '@voqalize/client-transport'

export async function startVoice({config,enableMic,lang,scenario,focus,signal,onPlan,onEnd,onReady}){
  if (!config.key.startsWith('pk_live_')) throw Error('Missing publishable key')
  // English is the hosted default. For other languages specify both legs.
  const settings=lang==='en'?{record:false}:{
    tts:{language:lang,voice:'aurivox-1/aditya'},stt:{language:lang},record:false
  }
  const response=await fetch('https://signal.voqalize.com/api/v1/sessions.connect',{
    method:'POST',headers:{Authorization:'Bearer '+config.key,'Content-Type':'application/json'},
    body:JSON.stringify({agent_id:config.agent,init:{lang,scenario,focus},
      config:settings}),
    signal:AbortSignal.any([signal,AbortSignal.timeout(15000)])
  })
  if(!response.ok){
    const body=await response.json().catch(()=>({}))
    const code=body.error?.code
    const info=(body.info||body.error?.message||'').toString().replace(/(?:sk_|pk_|Bearer )[^ ]+/g,'…').slice(0,140)
    const detail=code==='concurrency_limit'?'Another call is active. Try again shortly.':info
    throw Error(['Voqalize returned '+response.status,code,detail].filter(Boolean).join(' · '))
  }
  const params=await response.json()
  params.webrtc_request_params.headers=new Headers(params.webrtc_request_params.headers)
  signal.throwIfAborted()
  if(params.ice_config?.ice_servers&&!params.ice_config.iceServers){
    params.ice_config.iceServers=params.ice_config.ice_servers
  }
  let ready=false
  const audio=new Audio()
  audio.autoplay=true
  const mediaManager=new VoqalizeMediaManager()
  const detach=mediaManager.bindOutputElement(audio)
  function cleanup(){
    detach()
    audio.pause()
    audio.srcObject=null
  }
  const client=new PipecatClient({
    transport:createVoqalizeTransport({mediaManager,waitForICEGathering:true}), enableMic, enableCam:false,
    callbacks:{
      onTrackStarted:(track,participant)=>{
        if(track.kind!=='audio'||participant?.local)return
        audio.srcObject=new MediaStream([track])
        audio.play().catch(()=>{}) // Media manager retries on the next gesture.
      },
      onUICommand:({command,payload})=>{if(command==='show_plan')onPlan(payload)},
      onBotReady:()=>{ready=true;onReady()},
      onDisconnected:()=>{cleanup();if(ready)onEnd()},
      onError:()=>{
        onEnd('Voice session failed. Try typing instead.')
        client.disconnect().catch(()=>{})
      }
    }
  })
  try{
    signal.addEventListener('abort',()=>{client.disconnect().catch(()=>{})},{once:true})
    let timer
    try {
      await Promise.race([client.connect(params),new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(Error('Voice connection timed out')),25000)
      })])
    } finally { clearTimeout(timer) }
    return client
  }catch(err){cleanup();client.disconnect().catch(()=>{});throw err}
}
