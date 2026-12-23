"""QueueRescue's read-only scheduling assistant. One isolated session per shift."""
import json
from dataclasses import dataclass
from uuid import uuid4
import sentry_sdk as sdk
from router import Desk, MODEL, OBS
from rescue import planner as p
from rescue.commands import Request, interpret

NAME='QueueRescue'
MODES=('dashboard','projected','focused')
TOOLS={'find_cover':'Find the smallest extra cover proposal','next_cover':'Move the earliest proposed slot later',
       'check_queue':'Count scheduled visits with confirmed staffing'}
PHRASES={'find_cover':'find extra cover','next_cover':'try later','check_queue':''}
NET=Desk()

def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True)

def message(role,text):
    return compact([dict(role=role,parts=[dict(type='text',content=text)])])

def dashboard(s,tool):
    # Same composition and ordering as the published api/index.py plan() handler.
    result=interpret(Request(scenario=s,command=PHRASES[tool]))
    state=p.Scenario(**result['scenario'])
    plans=p.report(state)
    return state,dict(**result,plans=plans,window=p.return_window(state),
                      offer=p.cover_offer(state,plans[state.plan]),alternate=p.alternatives(state))

def facts(tool,cur,offer):
    if tool=='check_queue':
        return dict(outcome='outcome_counted',scheduled=cur['scheduled'],callbacks=cur['callbacks'])
    return dict(outcome='outcome_'+('full' if not cur['callbacks'] else 'available' if offer['slots'] else 'exhausted'),
                scheduled=cur['scheduled'],after=offer['scheduled'],callbacks=offer['callbacks'],
                slots=offer['slots'],displaced=offer['displaced'],recovered=offer['recovered'])

def describe(f):
    if f['outcome']=='outcome_counted':
        remaining = f['callbacks']
        follow_up = "1 needs a callback." if remaining == 1 else f"{remaining} need a callback."
        return f"{f['scheduled']} of 18 visits fit. {follow_up}"
    if f['outcome']=='outcome_full':
        return 'All 18 already fit. No extra slot is needed.'
    if f['outcome']=='outcome_exhausted':
        return f"No extra slot can help under these constraints. {f['callbacks']} callbacks remain."
    slots=', '.join(p.clock(t) for t in f['slots'])
    alert=f" Review {len(f['displaced'])} newly displaced." if f['displaced'] else ''
    return f"Request {slots}. {f['scheduled']} → {f['after']} of 18. Proposal only."+alert

@dataclass
class Memo:
    state: str
    current: dict
    offer: dict

class Agent:
    def __init__(self,state,mode):
        if mode not in MODES:
            raise ValueError('Unknown mode')
        self.state=state.model_copy(deep=True)
        self.mode=mode
        self.memo=None
        self.conversation='demo-'+uuid4().hex[:16]
        self.turn=0

    def attrs(self,op):
        return {'sentry.op':'gen_ai.'+op,'gen_ai.operation.name':op,'gen_ai.agent.name':NAME,
                'gen_ai.conversation.id':self.conversation,'qr.variant':self.mode,'qr.turn':self.turn}

    def model(self,prompt,phase,summary):
        attrs={**self.attrs('chat'),'gen_ai.provider.name':'local','gen_ai.request.model':MODEL,
               'qr.phase':phase,'gen_ai.input.messages':message('user',summary)}
        if phase=='select':
            attrs['gen_ai.tool.definitions']=compact([dict(name=k,description=v) for k,v in TOOLS.items()])
        with sdk.start_span(name='chat '+MODEL,attributes=attrs) as m:
            out=NET.generate(prompt)
            m.set_attributes({'gen_ai.response.model':MODEL,'gen_ai.usage.input_tokens':out['input'],
                 'gen_ai.usage.output_tokens':out['output'],'qr.min_probability':out['confidence'],
                 'gen_ai.output.messages':message('assistant',' '.join(out['tokens'])),
                 'gen_ai.response.finish_reasons':'["stop"]','qr.input_redacted':prompt!=summary})
        return out

    def focused(self,tool):
        s=self.state
        if tool=='check_queue':
            return p.schedule(s,s.plan),None,False
        hit=self.memo is not None and self.memo.state==compact(s.model_dump())
        cur=self.memo.current if hit else p.schedule(s,s.plan)
        prior=self.memo.offer if hit else None
        if tool=='next_cover':
            prior=prior or p.cover_offer(s,cur)
            if prior['slots']:
                s=s.model_copy(update={'request_from':prior['slots'][0]+15})
                # This bound applies only to hypothetical capacity. Existing staffing is unchanged.
                prior=None
        offer=prior or p.cover_offer(s,cur)
        self.state=s
        self.memo=Memo(compact(s.model_dump()),cur,offer)
        return cur,offer,hit

    def execute(self,tool):
        args={'delay':self.state.delay,'request_from':self.state.request_from}
        attrs={**self.attrs('execute_tool'),'gen_ai.tool.name':tool,'gen_ai.tool.description':TOOLS[tool],
               'gen_ai.tool.call.arguments':compact(args)}
        with sdk.start_span(name='execute_tool '+tool,attributes=attrs) as span:
            if self.mode=='focused':
                cur,offer,hit=self.focused(tool)
                payload=None
            else:
                self.state,payload=dashboard(self.state,tool)
                cur=payload['plans'][self.state.plan]; offer=payload['offer']; hit=False
            result=facts(tool,cur,offer)
            # The baseline forwards the dashboard, the other paths only the decision fields.
            body=compact(dict(**result,dashboard=payload) if self.mode=='dashboard' else result)
            span.set_attributes({'qr.payload_bytes':len(body.encode()),'qr.minutes_later':body.count('minutes later'),'qr.memo_hit':hit,
                                 'qr.lower_bound_min':self.state.request_from,
                                 'gen_ai.tool.call.result':compact(result),'qr.summary_only':self.mode=='dashboard'})
        return result,body,hit

    def ask(self,question):
        with sdk.isolation_scope():
            sdk.new_trace()
            return self._turn(question)

    def can_request(self, tool):
        # Preserve the original cold-start semantics in the three-way study.
        return True

    def _turn(self,question):
        self.turn+=1
        # Web and export entry points provide only a fixed list of fictional questions.
        with sdk.start_span(name='QueueRescue / '+self.mode,attributes={'sentry.op':'task','qr.variant':self.mode,
                            'qr.turn':self.turn,'qr.delay':self.state.delay}) as root:
            with sdk.start_span(name='invoke_agent '+NAME,attributes={**self.attrs('invoke_agent'),
                                    'gen_ai.input.messages':message('user',question)}) as a:
                start=self.state.model_copy(deep=True)
                one=self.model(question,'select',question)
                tool=one['tokens'][1] if len(one['tokens'])==3 else None
                record=dict(mode=self.mode,turn=self.turn,trace=root.trace_id,question=question,
                            tool=None,reply='Please clarify. I can only check the queue or propose cover.',
                            facts=None,input=one['input'],output=one['output'],hit=False,bytes=0,decisions=[one['tokens']])
                valid = tool in TOOLS and one['tokens']==['call',tool,'eos'] and one['confidence']>=.8
                if not valid:
                    reason = 'low_confidence' if one['confidence'] < .8 else 'clarify'
                    record['reason'] = reason
                    a.set_attribute('qr.review_reason', reason)
                elif not self.can_request(tool):
                    record.update(reason='no_current_proposal',
                        reply='No current offer to move. Find extra cover or check the queue?')
                    a.set_attributes({'qr.blocked': True, 'qr.review_reason': record['reason'],
                                      'qr.rejected_output': ' '.join(one['tokens'])})
                else:
                    f,body,hit=self.execute(tool)
                    short=question+' tool '+compact(f)
                    two=self.model(question+' tool '+body,'render',short)
                    record.update(tool=tool,input=record['input']+two['input'],output=record['output']+two['output'],
                                  bytes=len(body.encode()),hit=hit)
                    record['decisions'].append(two['tokens'])
                    expected=OBS[f['outcome'].removeprefix('outcome_')]
                    if two['tokens']==['respond',expected,'eos'] and two['confidence']>=.8:
                        record.update(facts=f,reply=describe(f))
                    else:
                        self.state=start
                        self.memo=None
                        record['reason']='render_mismatch'
                        a.set_attribute('qr.review_reason',record['reason'])
                        record['reply']='Model response inconsistent with planner. Manual review required.'
                        a.set_attribute('qr.blocked',True)
                        a.set_attribute('qr.rejected_output',' '.join(two['tokens']))
                a.set_attribute('gen_ai.output.messages',message('assistant',record['reply']))
                a.set_attribute('qr.review',not bool(record['facts']))
        return record

class DeskAgent(Agent):
    """Interactive desk. A later search needs an offer shown in this same shift."""
    def __init__(self, state, mode='focused'):
        super().__init__(state, mode)
        self.shown_for = None

    def can_request(self, tool):
        return tool != 'next_cover' or self.shown_for == compact(self.state.model_dump())

    def ask(self, question):
        # Invalidate on context change even if the old state is restored later.
        if self.shown_for != compact(self.state.model_dump()):
            self.shown_for = None
        result = super().ask(question)
        if result['tool'] in ('find_cover', 'next_cover'):
            fields = result.get('facts') or {}
            self.shown_for = compact(self.state.model_dump()) if fields.get('slots') else None
        return result
