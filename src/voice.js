import {PipecatClient} from '@pipecat-ai/client-js'
import {VoqalizeMediaManager,createVoqalizeTransport} from '@voqalize/client-transport'

export async function startVoice({config,enableMic,lang,scenario,focus,signal,onPlan,onEnd,onReady,onNotice=()=>{}}){
  signal.throwIfAborted()
  if (!config.key.startsWith('pk_live_')) throw Error('Missing publishable key')
  // Do not ask for recording or start a second session automatically.
  const settings=lang==='en'?{record:false}:{
    tts:{language:lang,voice:'aurivox-1/aditya'},stt:{language:lang},record:false
  }
  let response
  try{
    response=await fetch('https://signal.voqalize.com/api/v1/sessions.connect',{
      method:'POST',headers:{Authorization:'Bearer '+config.key,'Content-Type':'application/json'},
      body:JSON.stringify({agent_id:config.agent,init:{lang,scenario,focus},config:settings}),
      signal:AbortSignal.any([signal,AbortSignal.timeout(15000)])
    })
  }catch(error){
    signal.throwIfAborted()
    throw Error(error.name==='TimeoutError'?'Voice session request timed out':'Voice service could not be reached')
  }
  if(!response.ok){
    const body=await response.json().catch(()=>({}))
    const messages={
      brain_unreachable:'The voice server could not be reached. Tap to retry.',
      brain_disconnected:'The voice server disconnected. Tap to reconnect.',
      concurrency_limit:'Another call is active. Wait until it ends before retrying.',
      invalid_config:'The selected voice or language is unavailable.',
      origin_not_allowed:'This website is not allowed to start the voice agent.',
      agent_not_configured:'The voice agent is not configured.',
      recording_not_permitted:'Recording is unavailable.'
    }
    const code=body?.error?.code
    // Only show recognised provider error codes, never arbitrary response contents.
    const known=Object.hasOwn(messages,code)
    throw Error('Voqalize returned '+response.status+(known?' · '+code+' · '+messages[code]:''))
  }
  const params=await response.json()
  if(!params?.webrtc_request_params?.endpoint)throw Error('Voice service returned incomplete connection settings')
  params.webrtc_request_params.headers=new Headers(params.webrtc_request_params.headers)
  signal.throwIfAborted()
  if(params.ice_config?.ice_servers&&!params.ice_config.iceServers){
    params.ice_config.iceServers=params.ice_config.ice_servers
  }

  let live=false,closed=false,client,timer,stopHealth
  let resolveReady,rejectReady
  const ready=new Promise((resolve,reject)=>{resolveReady=resolve;rejectReady=reject})
  // A disconnect may arrive before we start awaiting the readiness promise.
  ready.catch(()=>{})
  const audio=new Audio()
  audio.autoplay=true
  const mediaManager=new VoqalizeMediaManager()
  const detach=mediaManager.bindOutputElement(audio)
  function cleanup(){
    if(closed)return
    closed=true
    clearTimeout(timer)
    signal.removeEventListener('abort',abort)
    try{stopHealth?.()}catch{}
    try{detach()}catch{}
    audio.pause()
    audio.srcObject=null
  }
  function terminate(message,notify=true){
    if(closed)return
    const wasLive=live
    cleanup()
    if(wasLive){
      if(notify)onEnd(message)
    }else rejectReady(Error(message||'Voice connection ended before it was ready'))
    if(client){
      try{client.disconnectBot?.()}catch{}
      try{Promise.resolve(client.disconnect()).catch(()=>{})}catch{}
    }
  }
  function abort(){terminate('Voice connection cancelled',false)}
  try{
    client=new PipecatClient({
      transport:createVoqalizeTransport({mediaManager,waitForICEGathering:true}), enableMic, enableCam:false,
      callbacks:{
        onTrackStarted:(track,participant)=>{
          if(closed||track.kind!=='audio'||participant?.local)return
          audio.srcObject=new MediaStream([track])
          audio.play().catch(()=>{if(!closed)onNotice('Audio playback is blocked. Tap the page or use the text response.')})
        },
        onUICommand:({command,payload})=>{if(!closed&&live&&command==='show_plan')onPlan(payload)},
        onBotReady:()=>{if(!closed)resolveReady()},
        onDisconnected:()=>terminate(live?'Voice connection ended. You can use the text desk.':'Voice connection ended before it was ready'),
        onError:()=>terminate('Voice session failed')
      }
    })
    // Newer transports expose network health. Keep compatibility with the pinned transport.
    if(typeof mediaManager.onCallHealthChanged==='function'){
      try{
        stopHealth=mediaManager.onCallHealthChanged(({connection}={})=>{
          if(closed||!connection)return
          const weak=['poor','bad'].includes(connection.uplink)||['poor','bad'].includes(connection.downlink)
          onNotice(connection.state==='reconnecting'?'Voice is reconnecting. Wait or switch to text.':
            weak?'Weak voice connection. Try Wi-Fi or switch to text.':'')
        })
      }catch{/* Health telemetry is optional. */}
    }
    signal.addEventListener('abort',abort,{once:true})
    signal.throwIfAborted()
    const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Voice connection timed out')),25000)})
    // The transport and bot-ready event are separate checkpoints.
    await Promise.race([Promise.all([client.connect(params),ready]),deadline])
    if(closed||signal.aborted)throw Error('Voice connection cancelled')
    live=true
    clearTimeout(timer)
    onReady()
    return client
  }catch(error){
    terminate(error.message,false)
    throw error
  }
}
