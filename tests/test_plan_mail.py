"""Legacy plan compatibility. These tests never connect to a mail service."""
from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from app.core.agent import ArbyAgent
from app.core.mailer import Mailer, render_plan
from app.core.plan_records import keyed_plan, entries_for_day

DAY='2026-12-22'
PLAN={'summary_message':'Our dinner & drinks', 'days':[
    {'date':DAY,'breakfast':{'name':'Fruit'},
     'entries':[{'name':'Lime & mint', 'ingredients':['2 limes','Mint'],'instructions':['Stir <slowly>.'],
                 'time':'15:31','servings':1,'label':'Drink','notes':'my personal note'},
                {'name':'Hot cocoa','time':'15:31','label':'Drink'}],
     'late snack':{'name':'Almonds'}}],
    'shopping_list':['Kiwis & pears']}


class PlanMail(unittest.TestCase):
    def test_composed_output_preserves_repeated_clocks_and_escapes_html(self):
        original=deepcopy(PLAN)
        text,html=render_plan(PLAN)
        self.assertEqual(PLAN,original)
        self.assertIn('Lime &amp; mint',html)
        self.assertIn('Stir &lt;slowly&gt;.',html)
        self.assertNotIn('my personal note',html)
        self.assertIn('Kiwis & pears',text)
        self.assertIn('Hot cocoa',text)
        self.assertIn('Fruit',text)
        self.assertIn('Almonds',text)
        self.assertEqual(text.count('15:31'),2)
        mailer=Mailer({'EMAIL_SENDER':'sender@example.test','EMAIL_RECEIVER':'a@example.test,b@example.test'})
        with patch('app.core.mailer.smtplib.SMTP_SSL') as smtp:
            msg=mailer.compose(PLAN)
            self.assertEqual(len(msg['To'].addresses),2)
            self.assertIn('Arby plan',str(msg['Subject']))
            self.assertEqual([p.get_content_type() for p in msg.iter_parts()],['text/plain','text/html'])
            self.assertFalse(mailer.send_detailed_plan(PLAN))
            smtp.assert_not_called()

    def test_keyed_days_keep_history_and_do_not_displace_another_drink(self):
        agent=ArbyAgent.__new__(ArbyAgent)
        agent.calendar_manager=Mock()
        agent.calendar_manager.load_calendar.return_value={DAY:{'dinner':{'name':'Make your own'}}}
        agent.mailer=Mock()
        agent.load_history=Mock(return_value=[])
        agent.history_file='skipped'
        with patch('app.core.agent.write_json') as write:
            agent.finalize_plan(PLAN)
        records=agent.calendar_manager.update_calendar.call_args.args[0][DAY]
        self.assertEqual(len(records),5)
        drinks=[key for key,meal in records.items() if meal.get('label')=='Drink']
        self.assertEqual(len(drinks),2)
        self.assertEqual(records['dinner']['name'],'Make your own')
        history=write.call_args.args[1][0]['meals']
        self.assertEqual(drinks,[meal['meal_type'] for meal in history if meal.get('label')=='Drink'])
        prepared=agent.mailer.send_detailed_plan.call_args.args[0]
        self.assertEqual(prepared,keyed_plan(prepared))
        self.assertEqual(len(list(entries_for_day(prepared['days'][0]))),4)
