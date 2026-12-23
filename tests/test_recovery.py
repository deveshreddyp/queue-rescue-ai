import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from api.index import app
from rescue.commands import Request,interpret
from rescue.planner import Scenario, cover_offer, schedule, PLANS
from evidence import shifts, check, measure

client=TestClient(app)
late=Scenario(delay=120,deadlines={'14':210})

def turn(command,scenario=late,focus=None):
    return interpret(Request(scenario=scenario,command=command,focus=focus))

def test_proposal():
    answer=client.post('/api/plan',json={'scenario':late.model_dump(),'command':'Find extra cover'}).json()
    current=answer['plans']['balanced']
    offer=answer['offer']
    assert current['scheduled']==17 and offer['slots']==[30]
    assert offer['recovered']==[5] and offer['displaced']==[]
    assert answer['action']=='cover' and '12:30 PM' in answer['text']
    assert answer['scenario']==late.model_dump()
    preview=Scenario(delay=120,deadlines={'14':210},extra=[30])
    after=schedule(preview,'balanced')
    assert after['scheduled']==18 and not cover_offer(preview)['slots']
    for item in offer['changes']:
        r=after['rows'][item['id']-1]
        assert (r['start'],r['doctor'])==(item['after'],item['doctor'])
    assert answer['alternate']['scheduled']==12

def test_infeasible():
    failed=Scenario(delay=120,deadlines={'1':0},locked=[2])
    assert cover_offer(failed)['callbacks']>=2
    assert not cover_offer(Scenario(cover=False,delay=300))['slots']
    assert not cover_offer(Scenario(plan='continuity',delay=300))['slots']

@pytest.mark.parametrize('extra',[[15],[300],[30,30],[-15],[27],['30'],[True]])
def test_invalid_offers(extra):
    assert client.post('/api/plan',json={'scenario':{'extra':extra}}).status_code==422

@pytest.mark.parametrize('declined',[[1,1],[0],[19],['1'],[True]])
def test_invalid_transfer(declined):
    assert client.post('/api/plan',json={'scenario':{'declined':declined}}).status_code==422

@pytest.mark.parametrize('focus',[0,19,True,'1'])
def test_invalid_focus(focus):
    assert client.post('/api/plan',json={'focus':focus,'command':'They declined cover'}).status_code==422

@pytest.mark.parametrize('command',["Find extra cover","Can we get more cover?","He can't return earlier","How much extra cover do we need?",
                                  "అదనపు సమయం","ಹೆಚ್ಚುವರಿ ಸಮಯ","अतिरिक्त समय"])
def test_offer_language(command):
    r=turn(command)
    assert r['action']=='cover' and r['scenario']==late.model_dump()

@pytest.mark.parametrize('command',["Don't lock patient 3","patient 15 and patient 14 by four","They declined cover",
                                  "What if patient 14 must leave by 4 PM?", "Patient 9 by 17:30", "patient 4 by 3:00 am",
                                  "patient 4 by 4:65","patient 4 by 400","never apply","do not use cover","give 3 more slots"])
def test_ambiguous(command):
    r=turn(command)
    assert r['action']=='help' and r['scenario']==late.model_dump()

def test_what_if():
    r=turn('What if there is no cover?')
    assert r['action']=='whatif' and '12 visits fit' in r['text']
    assert r['scenario']==late.model_dump()
    assert turn('What if no cover?',Scenario(cover=False))['action']=='info'

def test_composed_turn():
    r=turn('The doctor is two hours late, find extra cover',Scenario(delay=30))
    assert r['action']=='cover' and r['scenario']['delay']==120 and '12:30 PM' in r['text']
    assert turn('an hour and a half late')['scenario']['delay']==90
    assert turn('a half hour late')['scenario']['delay']==30

def test_conversation():
    r=turn('Who needs a callback?')
    assert r['patient']==5 and r['action']=='callbacks'
    assert 'eligible slots' in turn('Why?',focus=5)['text']
    for phrase in ['They declined cover',"They can't switch","She refused a transfer"]:
        rejected=turn(phrase,focus=5)
        assert rejected['scenario']['declined']==[5]
    s=Scenario(**rejected['scenario'])
    assert schedule(s,'balanced')['rows'][4]['doctor']!=1
    assert turn('They can stay until four PM',s,5)['scenario']['deadlines']['5']==240
    assert turn('They accept a transfer',s,5)['scenario']['declined']==[]
    assert turn('Explain patient 3',s,5)['patient']==3
    assert turn('Show callbacks',Scenario(delay=0))['patient'] is None

def test_coverage_options():
    for n,s in enumerate(shifts(60,8127)):
        s.extra=[0,30] if n%2 else []
        previous=s.model_copy(deep=True)
        check(s,PLANS[n%3])
        assert s==previous

def test_reproduce_evidence():
    assert measure()==json.loads((Path(__file__).parents[1]/'src'/'evidence.json').read_text())

def test_renegotiate():
    r=turn('Try later')
    later=Scenario(**r['scenario'])
    assert later.request_from==45 and later.delay==120
    assert later.extra==[] and schedule(later,'balanced')['scheduled']==17
    assert cover_offer(later)['slots']==[60]
    for text in ["No extra cover before one PM","Find extra cover from 1 PM"]:
        assert turn(text)['scenario']['request_from']==60
    assert turn('Find extra cover after 1 PM')['scenario']['request_from']==61
    assert turn("Reset cover search",later)['scenario']['request_from']==0
    assert turn('Find extra cover after 11 AM')['action']=='help'
    assert turn('Find extra cover from 1:95 pm')['action']=='help'
    assert turn('Find extra cover from 5 pm')['scenario']['request_from']==300
    for n,state in enumerate(shifts(90,291)):
        state.request_from=(n*13)%301
        check(state,PLANS[n%3])

def test_wire_followup():
    import asyncio
    from voqalize.conformance import DirectConnection, VoqalizeDriver, brain_server, generate_keypair, mint_voqalize_token
    from api.index import RescueBrain
    async def exercise():
        keys=generate_keypair()
        async with brain_server(RescueBrain,public_keys=keys.public_pem) as server:
            token=mint_voqalize_token(private_key_pem=keys.private_pem,session_id='rescue',agent_id='agent_test')
            d=VoqalizeDriver(DirectConnection(server.url,'rescue',token=token),session_id='rescue',default_timeout=6)
            await d.open()
            try:
                await d.start_session(init={'lang':'en','scenario':late.model_dump()})
                for text,action,needle in [
                    ('Who needs a callback?', 'callbacks', 'Patient 5'),
                    ('Why?', 'detail', 'eligible slots'),
                    ('They declined cover', 'preview', 'Transfer declined'),
                    ('They accept a transfer', 'preview', 'Patient 5'),
                    ('Find extra cover', 'cover', '12:30 PM'),
                    ('Try later', 'cover', '1:00 PM'),
                    ('What if no cover?', 'whatif', '12 visits fit'),
                    ('Approve', 'review', 'Review')]:
                    reply=await d.user_says(text)
                    assert reply.completed and needle in reply.text
                    assert d.ui_commands[-1]['payload']['action']==action
                    assert not d.ui_commands[-1]['payload']['scenario']['extra']
                assert not d.errors
            finally:
                await d.aclose()
    asyncio.run(exercise())


def test_multiple_callbacks_require_explicit_subject():
    result=turn('Who needs a callback?',Scenario(delay=150))
    assert result['action']=='callbacks' and result['patient'] is None
    assert turn('they declined cover',focus=result['patient'])['action']=='help'

@pytest.mark.parametrize('command', ['patient 5 by 2 or 3 pm','patient 9 is not locked','should I lock patient 3','patient 5 and 6 decline cover'])
def test_ambiguous_patient_changes(command):
    answer=turn(command)
    assert answer['action']=='help' and answer['scenario']==late.model_dump()
