"""Offline regressions for observed QueueRescue call behaviours.

No hosted calls, private data or fabricated user feedback.
"""
import unittest
from rescue.commands import Request, interpret
from rescue.planner import Scenario, schedule, cover_offer, return_window

class CallHistoryTests(unittest.TestCase):
    def setUp(self):
        self.scenario = Scenario(delay=120, deadlines={'14': 210})
    def ask(self, phrase, scenario=None, focus=None):
        return interpret(Request(scenario=scenario or self.scenario, command=phrase, focus=focus))
    def test_requeue_is_preview_only(self):
        for phrase in ('Requeue everything.', 'Please reschedule everyone', 'Replan the queue',
                       'recalculate the schedule', 'Rearrange all appointments', 'Compare plants.'):
            with self.subTest(phrase=phrase):
                result=self.ask(phrase)
                self.assertEqual(result['action'],'compare')
                self.assertEqual(result['scenario'],self.scenario.model_dump())
                self.assertTrue(result['text'].startswith('Balanced fits 17 visits.'))
                self.assertIn('Same doctor: 12',result['text'])
    def test_requeue_keeps_patient_constraints(self):
        case=Scenario(delay=105,deadlines={'4':60,'14':210},locked=[3],declined=[7],protect=True,
                      cover=True,request_from=60,extra=[0])
        result=self.ask('Requeue everything',case)
        self.assertEqual(result['scenario'],case.model_dump())
        self.assertIn(str(schedule(case,'balanced')['scheduled']),result['text'])
    def test_no_unsafe_inferences(self):
        for phrase in ("Don't requeue everything", "Cancel all", "Book everyone", "Requeue all appointments and delete them",
                       "Requeue everything without telling anyone","Patient 4 and patient 5 leave by 4 PM"):
            with self.subTest(phrase=phrase):
                result=self.ask(phrase)
                self.assertEqual(result['action'],'help')
                self.assertEqual(result['scenario'],self.scenario.model_dump())
    def test_historical_callback_and_followup(self):
        first=self.ask('Who needs a callback?')
        self.assertEqual(first['action'],'callbacks')
        self.assertEqual(first['patient'],5)
        self.assertTrue(first['text'].startswith('Callback: Patient 5.'))
        follow=self.ask('Why?',focus=first['patient'])
        self.assertEqual(follow['patient'],5)
        self.assertIn('eligible slots',follow['text'])
        self.assertEqual(follow['scenario'],self.scenario.model_dump())
    def test_cover_decision_frontloaded(self):
        first=self.ask('Find extra cover')
        self.assertEqual(first['action'],'cover')
        self.assertTrue(first['text'].startswith('12:30 PM. 18 visits would fit.'))
        self.assertEqual(cover_offer(self.scenario)['slots'],[30])
        later=self.ask('Try later',Scenario(**first['scenario']))
        self.assertTrue(later['text'].startswith('1:00 PM. 18 visits would fit.'))
        self.assertEqual(later['scenario']['extra'],[])
        self.assertEqual(later['scenario']['delay'],120)
        self.assertEqual(cover_offer(Scenario(**later['scenario']))['slots'],[60])
    def test_fit_everyone_preserves_preview(self):
        response=self.ask('Fit everyone')
        self.assertEqual(response['action'],'window')
        self.assertIn('1:45 PM',response['text'])
        self.assertEqual(response['scenario'],self.scenario.model_dump())
        self.assertEqual(return_window(self.scenario)['latest'],105)

if __name__=='__main__':
    unittest.main()
