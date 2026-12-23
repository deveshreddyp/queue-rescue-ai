"""Tiny local action language model. Learned, single-head attention over words.
The decoder predicts tokens one at a time, conditioned on the previous output.
No external inference, regex intent rules, or model-supplied appointment times.
"""
import re
from pathlib import Path
import numpy as np

WEIGHTS = Path(__file__).with_name("desk.npz")
MODEL = "desk-attention-v1"
TOKENS = re.compile(r"[a-z_]+|[0-9]+|[^\s]", re.I)
OUTPUT = "bos call find_cover next_cover check_queue respond propose keep_queue no_option report_count clarify eos".split()
SEEDS = {
    'call find_cover': ('find cover', 'find extra cover', 'request spare capacity', 'get more help',
                        'look for more coverage', 'find another doctor', 'find a backup', 'extra cover needed',
                        'ask for spare slots', 'look for an extra slot', 'borrow some time', 'need extra capacity'),
    'call next_cover': ('try later', 'next opening', 'next option', 'a later time', 'too early',
                        'something later', 'go later', 'try the next slot', 'find a later slot',
                        'the next cover option', 'later please', 'any later cover', 'later'),
    'call check_queue': ('how many visits fit', 'count visits', 'check the queue', 'who is waiting',
                         'how many fit', 'current count', 'queue status', 'check capacity', 'current appointments'),
    'respond clarify': ('cancel', 'apply this plan', 'confirm', 'book it', 'delete visits',
                        'book the cover', 'send messages', 'contact everyone', 'make changes', 'hello', 'help'),
}
# Labels for the last tool evidence, distinct from model response tokens.
OBS = {'available':'propose', 'full':'keep_queue', 'exhausted':'no_option', 'counted':'report_count'}

def tokenize(text):
    return TOKENS.findall(text.lower())

def training_rows():
    for target, seeds in SEEDS.items():
        for s in seeds:
            for a in ('', 'please ', 'can we ', 'could you '):
                for b in ('', ' now', '?'):
                    yield a+s+b,target
    for evidence,resp in OBS.items():
        for n in range(19):
            for ask in ('try later','need extra cover','count visits'):
                for pad in ('', ' rows schedule time after visit ' * (n+1)):
                    yield f'{ask} tool {pad} outcome_{evidence} scheduled {n} callbacks {18-n} slots [ ]', 'respond '+resp

def softmax(x):
    e=np.exp(x-x.max(axis=1,keepdims=True))
    return e/e.sum(axis=1,keepdims=True)

def train():
    rng=np.random.default_rng(917)
    pairs=list(training_rows())
    vocab=['?unk']+sorted({w for text,_ in pairs for w in tokenize(text)})
    vi={w:i for i,w in enumerate(vocab)}
    n,d,k=len(vocab),32,len(OUTPUT)
    bag=np.zeros((len(pairs),n))
    prev=[]; label=[]
    for i,(text,target) in enumerate(pairs):
        for word in tokenize(text):
            bag[i,vi[word]]+=1
        seq=[OUTPUT.index(t) for t in ('bos '+target+' eos').split()]
        prev.extend(seq[:-1]);label.extend(seq[1:])
    x=np.repeat(bag,3,axis=0)
    y=np.eye(k)[label]
    p=np.eye(k)[prev]
    # Token salience, value embeddings, previous-token embeddings, decoder and bias.
    w=[np.zeros(n), rng.normal(0,.12,(n,d)), rng.normal(0,.2,(k,d)),
       rng.normal(0,.2,(d,k)),np.zeros(k)]
    m=[np.zeros_like(a) for a in w]; v=[a.copy() for a in m]
    for step in range(1,681):
        idx=rng.integers(len(x),size=160)
        a,b,c=x[idx],p[idx],y[idx]
        s,e,r,out,bias=w
        scores=a*np.exp(s)
        att=scores/scores.sum(axis=1,keepdims=True)
        h=np.tanh(att@e+b@r)
        grad=(softmax(h@out+bias)-c)/len(idx)
        dh=(grad@out.T)*(1-h*h)
        da=dh@e.T
        grads=[(att*(da-(da*att).sum(axis=1,keepdims=True))).sum(axis=0),
               att.T@dh,b.T@dh,h.T@grad,grad.sum(axis=0)]
        for i,g in enumerate(grads):
            m[i]=.9*m[i]+.1*g
            v[i]=.999*v[i]+.001*g*g
            w[i]-=.035*(m[i]/(1-.9**step))/(np.sqrt(v[i]/(1-.999**step))+1e-8)
    # Map out-of-vocabulary pieces to a neutral embedding with small nonzero attention.
    w[0][0]=-5.; w[1][0]=0.
    np.savez_compressed(WEIGHTS,vocab=vocab,s=w[0],e=w[1],r=w[2],out=w[3],bias=w[4])
    net=Desk()
    print(len(pairs),'examples',sum(t.size for t in w),'parameters',
          sum(' '.join(net.generate(x)['tokens'][:-1])==y for x,y in pairs),'training matches')

class Desk:
    def __init__(self):
        with np.load(WEIGHTS,allow_pickle=False) as weights:
            self.vi={w:i for i,w in enumerate(weights['vocab'])}
            self.s,self.e,self.r,self.out,self.bias=(weights[k] for k in ('s','e','r','out','bias'))

    def generate(self,prompt):
        words=tokenize(prompt)
        if not words or len(words)>50000:
            raise ValueError("Prompt outside the bounded simulation")
        ids=[self.vi.get(w,0) for w in words]
        counts=np.bincount(ids,minlength=len(self.vi))
        att=counts*np.exp(self.s)
        context=(att/att.sum())@self.e
        prev=0; tokens=[]; confidence=[]
        for _ in range(5):
            logits=np.tanh(context+self.r[prev])@self.out+self.bias
            probs=softmax(logits[None,:])[0]
            prev=int(probs.argmax()); tokens.append(OUTPUT[prev]); confidence.append(float(probs[prev]))
            if tokens[-1]=='eos':
                break
        return dict(tokens=tokens,confidence=min(confidence),input=len(ids),output=len(tokens))

if __name__=='__main__':
    train()
