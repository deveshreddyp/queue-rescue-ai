import json,unittest,tempfile
from unittest.mock import patch
from pathlib import Path
from collections import Counter
import study,telemetry
from agent import DeskAgent, Agent, NET, p, MODES, dashboard, facts, compact

class Lab(unittest.TestCase):
    def setUp(self):
        self.transport=telemetry.setup()

    def tearDown(self):
        telemetry.sdk.flush(timeout=5)
        telemetry.sdk.get_client().close()

    def test_retrieved_working_times(self):
        desk=Agent(study.CASE,'focused')
        for i,t in enumerate([30,60,90]):
            r=desk.ask(study.TURNS[i])
            self.assertEqual(r['facts']['slots'],[t])
            self.assertEqual(r['facts']['after'],18)
            self.assertEqual(r['facts']['scheduled'],17)
            self.assertEqual(r['hit'],bool(i))
            self.assertEqual(desk.state.extra,[])

    def test_blocked_model_never_calls_twice(self):
        desk=Agent(study.CASE,'dashboard')
        with patch.object(desk,'execute',wraps=desk.execute) as tool:
            r=desk.ask(study.ASK)
        self.assertEqual(tool.call_count,1)
        self.assertEqual(r['decisions'][1][1],'next_cover')
        self.assertIsNone(r['facts'])
        self.assertEqual(desk.state,study.CASE)

    def test_one_word_probe(self):
        a=study.ablation()
        self.assertEqual(a['repeats'],49)
        self.assertEqual(a['outputs']['original']['input'],a['outputs']['reworded']['input'])
        self.assertEqual(a['outputs']['repeat_later']['input'],a['outputs']['repeat_afterward']['input'])
        self.assertEqual(a['outputs']['repeat_later']['tokens'][1],'next_cover')
        self.assertEqual(a['outputs']['repeat_afterward']['tokens'][1],'propose')

    def test_cold_and_repeated_search(self):
        # Compare slot sets, callbacks, recovered/displaced IDs and entire scenario, not just counts.
        for seed in list(study.states())[:20]:
            for first in ('find_cover','next_cover'):
                desk=Agent(seed,'focused')
                state=seed
                for tool in [first,'next_cover','next_cover','check_queue']:
                    state,ref=dashboard(state,tool)
                    result,_,_=desk.execute(tool)
                    self.assertEqual(result,facts(tool,ref['plans'][state.plan],ref['offer']))
                    self.assertEqual(desk.state,state)

    def test_no_stale_cross_shift_use(self):
        a=Agent(study.CASE,'focused')
        a.ask(study.ASK)
        a.state=p.Scenario(delay=75)
        r=a.ask('Try later')
        self.assertFalse(r['hit'])
        self.assertEqual(r['facts']['outcome'],'outcome_full')
        self.assertFalse(Agent(study.CASE,'focused').ask(study.ASK)['hit'])

    def test_offline_data_and_spans(self):
        with tempfile.TemporaryDirectory() as d:
            study.showcase(False,d)
            s=Path(d,'showcase.json').read_text()
            data=json.loads(s)
            self.assertEqual(len(data['spans']),25)
            for f in ['Ananya Rao','Dr Meera','sentry.io','admin@','https://','thread.id','/workspace']:
                self.assertNotIn(f,s)
            self.assertTrue(data['spans'][1]['attributes']['qr.blocked'])
            self.assertEqual(data['spans'][3]['attributes']['qr.minutes_later'],49)

    def test_ambiguous_prompt(self):
        a=Agent(study.CASE,'focused')
        r=a.ask('Can we find extra help')
        self.assertIsNone(r['tool'])
        self.assertEqual(a.state,study.CASE)

    def test_offline_even_if_env_set(self):
        with patch.dict('os.environ',{'SENTRY_DSN':'bad'}):
            self.assertIsInstance(telemetry.setup(),telemetry.Capture)
            with self.assertRaises(ValueError):
                telemetry.setup(True)

    def test_transport_contract_without_internet(self):
        # Patch network I/O at the SDK boundary. Not an ingestion test.
        with patch.dict('os.environ',{'SENTRY_DSN':'https://0123456789abcdef0123456789abcdef@o0.ingest.sentry.io/1'}), \
             patch.object(telemetry.Tee,'_send_request',autospec=True) as send:
            t=telemetry.setup(True)
            r=Agent(study.CASE,'focused').ask(study.ASK)
            spans=study.join([r],t)
            self.assertTrue(send.called)
            self.assertEqual(len(spans),5)
            telemetry.setup()


    def test_guard_before_tool(self):
        for q in ['Try later','Do we have any callbacks?', 'Could we borrow a slot?']:
            a=DeskAgent(study.CASE)
            with patch.object(a,'execute',wraps=a.execute) as tool:
                row=a.ask(q)
                tool.assert_not_called()
            self.assertEqual(row['reason'],'no_current_proposal')
            self.assertIsNone(row['facts'])
            self.assertEqual(a.state,study.CASE)
            spans=study.join([row],self.transport)
            agent=next(s for s in spans if s['trace']==row['trace'] and s['attributes']['sentry.op']=='gen_ai.invoke_agent')
            self.assertTrue(agent['attributes']['qr.blocked'])
            self.assertEqual(agent['attributes']['qr.review_reason'],'no_current_proposal')

    def test_offer_scope(self):
        a=DeskAgent(study.CASE)
        self.assertEqual(a.ask(study.ASK)['facts']['slots'],[30])
        self.assertEqual(a.ask('Try later')['facts']['slots'],[60])
        self.assertEqual(a.ask('Try later')['facts']['slots'],[90])
        old=a.state.model_copy(deep=True)
        a.state=p.Scenario(delay=75)
        self.assertIsNone(a.ask('Try later')['tool'])
        a.state=old
        self.assertIsNone(a.ask('Try later')['tool'])
        self.assertIsNone(DeskAgent(old).ask('Try later')['tool'])

    def test_blocked_and_empty_do_not_enable_next(self):
        a=DeskAgent(study.CASE,'dashboard')
        self.assertIsNone(a.ask(study.ASK)['facts'])
        self.assertIsNone(a.ask('Try later')['tool'])
        a=DeskAgent(p.Scenario(delay=75))
        self.assertFalse(a.ask(study.ASK)['facts']['slots'])
        self.assertIsNone(a.ask('Try later')['tool'])

    def test_explicit_recovery(self):
        a=DeskAgent(study.CASE)
        self.assertEqual(a.ask('Can we find extra help')['reason'],'low_confidence')
        self.assertEqual(a.ask(study.ASK)['facts']['slots'],[30])
        b=DeskAgent(study.CASE)
        self.assertEqual(b.ask('Do we have any callbacks?')['reason'],'no_current_proposal')
        self.assertEqual(b.ask('Check the queue')['facts']['callbacks'],1)

    def test_hint_and_threshold(self):
        from followup import probe
        p=probe()
        self.assertEqual(p['full']['no_hint']['tokens'][1],'next_cover')
        self.assertEqual(p['full']['both']['tokens'][1],'find_cover')
        self.assertTrue(p['full']['only_hint_and_facts']['allowed'])
        rows=p['sweeps']['later']
        self.assertTrue(rows[8]['allowed'])
        self.assertFalse(rows[9]['allowed'])
        self.assertEqual(rows[9]['tokens'][1],'propose')
        self.assertEqual(rows[11]['tokens'][1],'next_cover')
        self.assertGreater(rows[13]['confidence'],.8)
        self.assertFalse(rows[13]['allowed'])

if __name__=='__main__':
    unittest.main(verbosity=2)
