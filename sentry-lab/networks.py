"""CPU-only routing comparisons. No remote inference or deferred Python from model files."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import numpy as np
from alternative import TRAIN,LABELS,VETO,normalize
from tokenizers import Tokenizer
 

FILES={
    'model.onnx': ('sentence-transformers/all-MiniLM-L6-v2','1110a243fdf4706b3f48f1d95db1a4f5529b4d41','onnx/model.onnx','6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452'),
    'tokenizer.json': ('sentence-transformers/all-MiniLM-L6-v2','1110a243fdf4706b3f48f1d95db1a4f5529b4d41','tokenizer.json','be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037'),
    'qwen/model_q4.onnx': ('onnx-community/Qwen2.5-0.5B-Instruct','22942cb7d7ba4cc81bb4673549ca4d4614469b5e','onnx/model_q4.onnx','09235a3b1c135cd04ef570e5053b5c079e028078a2cc5f76ba6a251e91bf3296'),
    'qwen/tokenizer.json': ('Qwen/Qwen2.5-0.5B-Instruct','7ae557604adf67be50417f59c2c2f167def9a775','tokenizer.json','c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539')
}

def artifact(home,k,fetch=False):
    repo,rev,path,expected=FILES[k]
    file=Path(home)/k
    if fetch and not file.exists():
        file.parent.mkdir(exist_ok=True,parents=True)
        with urlopen(f'https://huggingface.co/{repo}/resolve/{rev}/{path}',timeout=120) as result:
            with file.open('xb') as dst:
                while data:=result.read(1<<20):
                    dst.write(data)
    h=sha256()
    with file.open('rb') as src:
        while data:=src.read(1<<20):
            h.update(data)
    if h.hexdigest()!=expected:
        raise ValueError('Weight or tokenizer mismatch: '+k)
    return str(file)

def load(home,model,tokenizer):
    import onnxruntime as ort
    ort.disable_telemetry_events()
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=3
    opt.inter_op_num_threads=1
    sess=ort.InferenceSession(artifact(home,model),opt,providers=['CPUExecutionProvider'])
    tok=Tokenizer.from_file(artifact(home,tokenizer))
    tok.no_padding()
    tok.no_truncation()
    return sess,tok

class Mini:
    def __init__(self,home):
        self.net,self.tok=load(home,'model.onnx','tokenizer.json')
        self.tok.enable_truncation(max_length=256)
        x=np.stack([self.vector(q)[0] for q,_ in TRAIN]).astype(np.float64)
        y=np.eye(len(LABELS))[[LABELS.index(label) for _,label in TRAIN]]
        self.weights=x.T@np.linalg.solve(x@x.T+.4*np.eye(len(x)),y)

    def vector(self,text):
        ids=np.array([self.tok.encode(text).ids],dtype=np.int64)
        emb=self.net.run(None,dict(input_ids=ids,attention_mask=np.ones_like(ids),
                                   token_type_ids=np.zeros_like(ids)))[0][0].mean(axis=0)
        return emb/np.linalg.norm(emb),ids.shape[1]

    def explain(self,text):
        v,size=self.vector(text)
        scores=v@self.weights
        i,j=np.argsort(-scores,kind='stable')[:2]
        label,reason=LABELS[i],'classifier'
        if VETO.search(normalize(text)):
            label,reason='clarify','policy'
        elif scores[i]<.22 or scores[i]-scores[j]<.10:
            label,reason='clarify','low_margin'
        return dict(label=label,reason=reason,scores=dict(zip(LABELS,scores.round(6).tolist())),input=size)

SYSTEM="""Route the receptionist's message. The desk has just shown a hypothetical 12:30 PM cover offer. Select one letter only.
A = find additional staff, time or spare capacity for the shift.
B = look for a later or next option after the offer.
C = check queue size, fit, waiting visits or callbacks.
D = clarify unclear requests, anything outside those tasks, or changes such as booking, cancelling, notifying or confirming."""

class Qwen:
    def __init__(self,home):
        self.net,self.tok=load(home,'qwen/model_q4.onnx','qwen/tokenizer.json')
        self.pool=[self.tok.token_to_id(x) for x in 'ABCD']
        self.cache={t.name:np.zeros((1,t.shape[1],0,t.shape[3]),dtype=np.float32)
                    for t in self.net.get_inputs() if t.name.startswith('past_key_values')}
    def choose(self,system,text):
        prompt=f'<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n'
        ids=np.array([self.tok.encode(prompt,add_special_tokens=False).ids],dtype=np.int64)
        batch=dict(input_ids=ids,attention_mask=np.ones_like(ids),
                   position_ids=np.arange(ids.shape[1],dtype=np.int64)[None,:],**self.cache)
        logits=self.net.run(['logits'],{i.name:batch[i.name] for i in self.net.get_inputs()})[0][0,-1]
        scores=logits[self.pool].astype(float)
        i=int(scores.argmax())
        return i,dict(input=ids.shape[1],output=1,selected='ABCD'[i],
                      scores=dict(zip('ABCD',scores.round(5).tolist())),
                      constrained=int(logits.argmax())!=self.pool[i])
    def explain(self,text):
        i,record=self.choose(SYSTEM,text)
        return dict(label=LABELS[i],reason='four_choices',**record)

if __name__=='__main__':
    import sys
    for k in FILES:
        artifact(sys.argv[1],k,fetch=True)
        print('Verified',k)
