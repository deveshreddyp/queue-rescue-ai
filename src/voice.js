import {PipecatClient} from '@pipecat-ai/client-js'
import {createVoqalizeTransport} from '@voqalize/client-transport'

export async function startVoice({config,lang,scenario,onPlan,onEnd,onReady}){
  if (!config.key.startsWith('pk_live_')) throw Error('Missing publishable key')
  const client=new PipecatClient({
    transport:createVoqalizeTransport(), enableMic:true, enableCam:false,
    callbacks:{
      onUICommand:({command,payload})=>{if(command==='show_plan')onPlan(payload)},
      onBotReady:onReady,onDisconnected:onEnd,
      onError:()=>onEnd('Voice session failed. Try typing instead.')
    }
  })
  const response=await fetch('https://signal.voqalize.com/api/v1/sessions.connect',{
    method:'POST',headers:{Authorization:'Bearer '+config.key,'Content-Type':'application/json'},
    body:JSON.stringify({agent_id:config.agent,init:{lang,scenario},
      config:{tts:{language:lang,voice:'aurivox-1/kavya'},stt:{languages:[lang]},record:false}}),
    signal:AbortSignal.timeout(15000)
  })
  if(!response.ok)throw Error('Voice session unavailable')
  const params=await response.json()
  params.webrtc_request_params.headers=new Headers(params.webrtc_request_params.headers)
  try{
    await client.connect(params)
    return client
  }catch(err){await client.disconnect().catch(()=>{});throw err}
}
