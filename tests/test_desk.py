import asyncio
from itertools import permutations
from random import Random
import pytest
from fastapi.testclient import TestClient
from voqalize.conformance import DirectConnection, VoqalizeDriver, brain_server, generate_keypair, mint_voqalize_token
from api.index import app, RescueBrain
from rescue.commands import interpret, Request
from rescue.planner import Scenario, assign, schedule, report, COVER, PLANS

client=TestClient(app)

def test_wire():
    async def exercise():
        keys=generate_keypair()
        async with brain_server(RescueBrain,public_keys=keys.public_pem) as server:
            token=mint_voqalize_token(private_key_pem=keys.private_pem,session_id='s1',agent_id='agent_test')
            d=VoqalizeDriver(DirectConnection(server.url,'s1',token=token),session_id='s1',default_timeout=6)
            await d.open()
            try:
                await d.start_session(init={'lang':'en'})
                t=await d.user_says('Doctor is delayed by two hours')
                assert t.completed and '120' in t.text
                a=(await d.collect_ui_commands(min_count=1))[0]
                assert a['command']=='show_plan'
                assert a['payload']['scenario']['delay']==120
                await d.send_ui_event('desk_changed',{'revision':2,'scenario':{'delay':60}})
                t=await d.user_says('Patient fourteen must leave by three thirty PM')
                assert t.completed
                b=d.ui_commands[-1]['payload']
                assert b['revision']==2 and b['scenario']['delay']==60
                assert b['scenario']['deadlines']=={'14':210}
                assert (await d.user_says('compare plans')).completed
                assert (await d.user_says('approve')).completed
                assert d.ui_commands[-1]['payload']['action']=='review'
                assert not d.errors
            finally:
                await d.aclose()
    asyncio.run(exercise())


@pytest.mark.parametrize("cmd,lang", [('ninety minutes late','en'),('डॉक्टर ९० मिनट देर से आएंगे','hi'),('ಡಾಕ್ಟರ್ ೯೦ ನಿಮಿಷ ತಡ','kn'),('డాక్టర్ ౯౦ నిమిషాలు ఆలస్యం','te')])
def test_languages(cmd,lang):
    r=interpret(Request(command=cmd,lang=lang,scenario=Scenario(delay=0)))
    assert r['scenario']['delay']==90 and r['action']=='preview'

@pytest.mark.parametrize("cmd",["-30 minutes","patient 0 by 4 PM","patient 14 by 4 am","patient 14 by 4:65", "1 hour and 70 minutes late", "minus 45 minutes","30 or 60 minutes late","one hundred minutes","two and a half hours late","500 minutes late","book everyone","patient 19 leave by 3 pm","delete all"])
def test_reject(cmd):
    assert interpret(Request(command=cmd))['action']=='help'

@pytest.mark.parametrize("scenario",[{'delay':-1},{'delay':999},{'delay':True},{'locked':[0]},{'deadlines':{'14':350}},{'plan':'custom'},{'locked':[1,1]}])
def test_api_reject(scenario):
    assert client.post('/api/plan',json={'scenario':scenario}).status_code==422

@pytest.mark.parametrize("command,delay",[("one hour and thirty minutes late",90),("two hours 15 minutes",135),("forty-five minutes",45),("an hour late",60),("75 min",75)])
def test_duration(command,delay):
    result=interpret(Request(command=command,scenario=Scenario(delay=0)))
    assert result['action']=='preview' and result['scenario']['delay']==delay

def test_health(monkeypatch):
    monkeypatch.setenv('VOQALIZE_PUBLIC_KEY','sk_invalid')
    monkeypatch.setenv('VOQALIZE_AGENT_ID','example')
    assert client.get('/api/health').json()['voice'] is None
    monkeypatch.setenv('VOQALIZE_PUBLIC_KEY','pk_live_local')
    response=client.get('/api/health')
    assert 'no-store' in response.headers['cache-control']
    assert response.json()==dict(status='ok',synthetic=True,voice=dict(agent='example',key='pk_live_local'))
    with client.websocket_connect('/api/voice?session_id=test') as ws:
        assert ws.receive()['code']==4000

def test_api():
    r=client.post('/api/plan',json={'command':'Patient 14 must leave by 3:30 PM'}).json()
    assert r['plans']['balanced']['scheduled']==18 and r['plans']['greedy']['scheduled']==17
    assert r['plans']['balanced']['rows'][13]['start']==195
    assert r['plans']['fifo']['scheduled']==14

def test_exact_small():
    rng=Random(11)
    for _ in range(50):
        c=[[rng.randrange(200) for j in range(6)] for i in range(4)]
        score=lambda a:sum(row[j] for row,j in zip(c,a))
        assert score(assign(c))==min(map(score,permutations(range(6),4)))

def test_invariants():
    for s in scenarios():
        for k,r in report(s).items():
            seen=set()
            assert r['scheduled']+r['callbacks']==18
            assert {x['id'] for x in r['rows']}==set(range(1,19))
            for x in r['rows']:
                t,d=x['start'],x['doctor']
                if t is None:
                    assert d is None
                    continue
                assert (t,d) not in seen
                seen.add((t,d))
                assert t>=x['booked'] and t+15<=x['deadline']<=300
                if x['fixed']:
                    assert t==x['booked']
                if d:
                    assert t in COVER and x['transfer'] and s.cover and k not in ('fifo','continuity')
                else:
                    assert t>=s.delay

def scenarios():
    rng=Random(414)
    for _ in range(300):
        yield Scenario(delay=rng.randrange(301),cover=rng.random()<.8,protect=rng.random()<.2,
                       locked=rng.sample(range(1,19),rng.randrange(4)),
                       deadlines={str(i):min(300,15*i+rng.randrange(5)*15) for i in rng.sample(range(1,19),4)})

if __name__=="__main__":
    delta=[]
    for s in scenarios():
        r=report(s)
        delta.append(r['balanced']['scheduled']-r['greedy']['scheduled'])
    print('scheduled vs first-fit',dict(more=sum(i>0 for i in delta),same=delta.count(0),fewer=sum(i<0 for i in delta),extra=sum(delta)))



def test_return_window():
    original=Scenario(delay=120,deadlines={'14':210})
    response=client.post('/api/plan',json={'scenario':original.model_dump(),'command':'Can we fit everyone?'}).json()
    assert response['action']=='window'
    assert response['scenario']==original.model_dump()
    assert response['window']==dict(latest=105,next_fit=17,missed=0,recovered=[{'id':5,'start':120}])
    assert "1:45 PM" in response['text']


def test_return_window_exhaustive():
    from rescue.planner import return_window
    for i,s in enumerate(list(scenarios())[:27]+[Scenario(deadlines={'1':0}),Scenario(cover=False)]):
        s.plan=PLANS[i%3]
        original=s.model_copy(deep=True)
        values=[(t,schedule(s.model_copy(update={'delay':t}),s.plan)['scheduled']) for t in range(0,301,15)]
        actual=return_window(s)
        assert actual['latest']==max((t for t,n in values if n==18),default=None)
        assert actual['missed']==18-max(n for _,n in values)
        assert s==original
