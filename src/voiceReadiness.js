// Warm the same application that handles /api/voice. Only this read is retryable.
const transient=new Set([408,500,502,503,504])
export class VoiceNotReady extends Error {}

function retryDelay(signal){
  return new Promise((resolve,reject)=>{
    signal.throwIfAborted()
    const timer=setTimeout(()=>{
      signal.removeEventListener('abort',cancel)
      resolve()
    },400)
    function cancel(){clearTimeout(timer);reject(signal.reason)}
    signal.addEventListener('abort',cancel,{once:true})
  })
}

async function check(signal){
  const response=await fetch('/api/health',{
    cache:'no-store',redirect:'error',signal:AbortSignal.any([signal,AbortSignal.timeout(12000)])
  })
  if(!response.ok){
    if(transient.has(response.status))return undefined
    throw new VoiceNotReady('Voice server unavailable. Try again later')
  }
  const data=await response.json()
  const voice=data?.voice
  // Only an explicit null means this installation uses browser speech.
  if(data?.status!=='ok'||data.synthetic!==true||voice!==null&&(
    typeof voice?.agent!=='string'||!voice.agent.trim()||voice.agent.startsWith('sk_')||
    typeof voice.key!=='string'||!/^pk_live_\S+$/.test(voice.key)
  ))throw new VoiceNotReady('Invalid voice server settings')
  return voice
}

export async function readVoiceConfig(signal,{retry=false,onRetry=()=>{}}={}){
  for(let attempt=0;attempt<=(retry?1:0);attempt++){
    signal.throwIfAborted()
    if(attempt){
      onRetry()
      await retryDelay(signal)
      signal.throwIfAborted()
    }
    try{
      const config=await check(signal)
      signal.throwIfAborted()
      if(config!==undefined)return config
    }catch(error){
      signal.throwIfAborted()
      if(error instanceof VoiceNotReady)throw error
      if(error.name!=='TypeError'&&error.name!=='TimeoutError')
        throw new VoiceNotReady('Invalid voice server response')
    }
  }
  throw new VoiceNotReady('Voice server did not respond. Tap to retry')
}
