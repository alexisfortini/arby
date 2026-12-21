"""Changes to saved plans must be specific, reversible and independent of paid AI."""
from copy import deepcopy
from unittest.mock import patch
import unittest

from app.core.capture import quick_reply
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class SavedPlanText(unittest.TestCase):
    context = {
        'today': '2026-12-15',
        'calendar': {
            '2026-12-08': {'breakfast': 'Overnight oats'},
            '2026-12-15': {'breakfast': 'Toast', 'lunch': {'name': 'Soup'}, 'other': {'name': 'Steamed rice'}},
            '2026-12-16': {'dinner': {'name': 'Mushroom rice'}},
            '2026-12-18': {'earlier': {'name': 'Tea', 'time': '09:00', 'completed': True, 'checked_steps': [0]},
                           'later': {'name': 'Tea', 'time': '17:00'}},
        }
    }

    def actions(self, phrase, extra=None):
        data = deepcopy(self.context)
        actions = quick_reply(phrase, data, extra or [])['actions']
        self.assertEqual(data, self.context)
        return actions

    def test_only_target_day_can_be_removed(self):
        self.assertFalse(self.actions('Remove tea on Wednesday'))
        self.assertFalse(self.actions('Remove tea on Friday'))
        self.assertFalse(self.actions('Remove tea on Friday and Saturday'))
        self.assertFalse(self.actions('Remove everything'))
        self.assertFalse(self.actions('Delete tea at 9am on Thursday'))
        for text in ('Remove tea at 5pm on Friday', 'Please remove the second tea on Friday.',
                     'Delete Friday’s tea at five pm', 'Remove the last tea on Friday from my calendar'):
            rows = self.actions(text)
            self.assertEqual([(x['tool'], x['payload']) for x in rows],
                             [('remove_meal', {'date':'2026-12-18','meal_type':'later'})], text)
        self.assertEqual(len(self.actions('Remove all tea on Friday')), 2)

    def test_sources_and_destinations_and_time_only(self):
        for text in ('Move tomorrow’s dinner to Friday at noon', 'Reschedule the dinner on Wednesday to Friday at noon',
                     'Move mushroom rice to 2026-12-18 at 12:00'):
            row = self.actions(text)[0]
            self.assertEqual(row['payload'], {'date':'2026-12-16','meal_type':'dinner','to_date':'2026-12-18','time':'12:00'})
        self.assertEqual(self.actions('Move Wednesday’s dinner to 6pm')[0]['payload']['to_date'], '2026-12-16')
        self.assertEqual(self.actions('Move today’s lunch to next Monday')[0]['payload']['to_date'], '2026-12-21')
        self.assertEqual(self.actions('Copy today’s breakfast to next Friday')[0]['payload']['date'], '2026-12-25')
        self.assertFalse(self.actions('Move Friday’s tea to today'))
        self.assertFalse(self.actions('Move Friday’s 9am tea to another time'))
        self.assertFalse(self.actions('Move ordinary tea at 10 am to Sunday'))
        self.assertFalse(self.actions('Move steamed rice to next week'))

    def test_weeks_keep_the_empty_days_and_clear_progress(self):
        for phrase in ('Copy this week to next week', 'Repeat this week'):
            actions = self.actions(phrase)
            self.assertEqual([a['payload']['date'] for a in actions],
                             ['2026-12-22']*3 + ['2026-12-23'] + ['2026-12-25']*2)
            self.assertTrue(all(a['tool']=='add_meal' for a in actions))
            first = actions[0]['payload']['meal_data']
            self.assertEqual(first['label'], 'Breakfast')
            self.assertEqual(first['name'], 'Toast')
            tea = actions[-2]['payload']['meal_data']
            self.assertEqual(tea['time'], '09:00')
            self.assertNotIn('completed', tea)
            self.assertNotIn('checked_steps', tea)
        last = self.actions('Copy last week’s breakfasts to this week')
        self.assertEqual([a['payload']['date'] for a in last], ['2026-12-15'])
        self.assertEqual(len(self.actions('Copy today’s plan to Friday')), 3)
        self.assertEqual(len(self.actions('Move everything from Friday to Monday')), 2)

    def test_quoted_entry_with_a_day_in_its_title_and_duplicates(self):
        rows = self.actions('Change “Tea” on 2026-12-18 at 17:00 to Cider')
        self.assertEqual(rows[0]['payload']['meal_type'], 'later')
        self.assertEqual(rows[0]['payload']['meal_data']['time'], '17:00')
        name = self.actions('Change “Tea” on 2026-12-18 at 17:00 to Iced matcha')
        self.assertEqual(name[0]['payload']['meal_data']['name'], 'Iced matcha')
        self.assertNotIn('ingredients', name[0]['payload']['meal_data'])
        rows = self.actions('Change the second “Tea” on 2026-12-18 to Cider')
        self.assertEqual(rows[0]['payload']['meal_type'], 'later')
        special = deepcopy(self.context)
        special['calendar']['2026-12-15']['lunch']['name'] = 'Sunday roast with peas'
        result = quick_reply('Change “Sunday roast with peas” on 2026-12-15 to Watermelon', special, [])
        self.assertEqual(result['actions'][0]['payload']['meal_type'], 'lunch')
        self.assertEqual(result['actions'][0]['payload']['meal_data']['name'], 'Watermelon')

    def test_no_undated_guess_for_multiple_entries(self):
        self.assertFalse(self.actions('Move rice to Friday'))
        self.assertFalse(self.actions('Move first rice to Friday'))
        self.assertFalse(self.actions('Remove breakfast from my plan'))
        self.assertFalse(self.actions('Swap tea with Friday’s tea'))
        self.assertFalse(self.actions('Swap today’s lunch and soup'))
        self.assertFalse(self.actions('Move it to tomorrow'))
        self.assertFalse(quick_reply('Move today’s lunch to Friday', {'today':'2026-12-15'}, [])['actions'])
        self.assertFalse(self.actions('Remove tea on Tuesday'))
        self.assertEqual(self.actions('Remove tea on Friday at 9am')[0]['payload']['meal_type'],'earlier')

    def test_specific_replacement_and_completion(self):
        row = self.actions('Replace today’s lunch with grilled turnips')[0]
        self.assertEqual(row['tool'],'set_meal')
        self.assertEqual(row['payload']['meal_data']['name'], 'Grilled turnips')
        self.assertEqual(row['payload']['meal_data']['label'],'Lunch')
        self.assertFalse(self.actions('Mark Friday’s first tea as done'))
        self.assertFalse(self.actions('Mark tea on Friday at 9am as unfinished')[0]['payload']['completed'])
        self.assertFalse(self.actions('Mark tea as whatever'))
        self.assertFalse(self.actions('Mark Friday’s first tea as uncooked')[0]['payload']['completed'])
        self.assertTrue(self.actions('Mark Friday’s second tea as done')[0]['payload']['completed'])


class SavedPlanJourneys(KitchenTestCase):
    day = '2026-12-15'

    def ask(self, text, conversation='new', model='builtin', **sources):
        dialog = self.api('/api/conversations/'+conversation+'/messages',
                          {'message':text, 'context':{'today':self.day, **sources}, 'model_id':model})
        result = dialog['messages'][-1]
        self.assertIn('proposal', result, result.get('content'))
        draft = result['proposal']
        path = '/api/conversations/'+dialog['id']+'/proposals/'+draft['id']
        return path, draft, dialog['id']

    def test_swap_matches_manual_semantics_and_undo(self):
        self.guest()
        left = self.add('Tomato toast', label='Lunch', time='12:00')['key']
        right = self.add('Dumplings', '2026-12-16', label='Dinner', time='18:00')['key']
        initial = self.calendar()
        path, draft, _ = self.ask("Swap today’s lunch with tomorrow's dinner")
        payload = draft['actions'][0]['payload']
        self.assertEqual(payload['original']['name'], 'Tomato toast')
        self.assertEqual(payload['other']['time'], '18:00')
        self.api(path, {'decision':'apply'})
        swapped = self.calendar()
        self.assertEqual(swapped[self.day][left]['name'],'Dumplings')
        self.assertEqual(swapped[self.day][left]['time'],'12:00')
        self.assertEqual(swapped[self.day][left]['label'],'Lunch')
        self.assertEqual(swapped['2026-12-16'][right]['name'],'Tomato toast')
        self.assertEqual(swapped['2026-12-16'][right]['time'],'18:00')
        self.api('/api/workspace/undo', {'proposal_id':draft['id']})
        self.assertEqual(self.calendar(), initial)

    def test_saved_followup_uses_only_accepted_entries(self):
        self.guest()
        self.add('Tea','2026-12-16')
        path, draft, conversation = self.ask('Add tea at 10am and juice at 11am')
        self.api(path,{'decision':'apply', 'actions':draft['actions'][:1]})
        url, draft, _ = self.ask('Move it to tomorrow at noon', conversation)
        self.assertEqual(len(draft['actions']),1)
        self.assertEqual(draft['actions'][0]['payload']['original']['time'],'10:00')
        self.api(url, {'decision':'apply'})
        self.assertNotIn(self.day,self.calendar())
        self.assertEqual(len(self.calendar()['2026-12-16']), 2)
        self.assertIn('12:00',[r.get('time') for r in self.calendar()['2026-12-16'].values()])
        url, draft, _ = self.ask('Copy that to Friday', conversation)
        self.assertEqual(draft['actions'][0]['payload']['date'],'2026-12-18')

    def test_chat_bulk_copy_selection_and_stale_replacement(self):
        self.guest()
        self.add('Soup', label='Lunch', time='12:30')
        self.add('Tea', '2026-12-18', time='15:30')
        self.add('Another soup', '2026-12-22', time='12:30')
        path, draft, _ = self.ask('Repeat this week')
        self.assertEqual(len(draft['actions']),2)
        self.api(path,{'decision':'apply', 'actions':draft['actions'][:1]})
        self.assertNotIn('2026-12-25',self.calendar())
        self.assertEqual(len(self.calendar()['2026-12-22']),2)
        path, draft, _ = self.ask('Replace today’s lunch with tacos')
        self.assertEqual(draft['actions'][0]['payload']['original']['name'],'Soup')
        self.add('Roll','2026-12-21')
        self.assertEqual(self.post(path,{'decision':'apply'}).status_code,400)
        self.assertEqual(next(iter(self.calendar()[self.day].values()))['name'],'Soup')

    def test_ai_copy_always_appends_and_never_overwrites(self):
        self.guest()
        old = self.add('Soup', label='Lunch', time='12:30')['key']
        other = self.add('Tea', '2026-12-18', time='15:30')['key']
        payload = {'date1':self.day, 'meal1':old,'date2':'2026-12-18','meal2':other}
        import json
        response = {'reply':'Copy?', 'actions':[{'tool':'copy_meal','summary':'Copy soup','payload':json.dumps(payload)}]}
        with patch.object(ModelManager,'choose', return_value='test'), patch.object(ModelManager,'generate',return_value=response):
            path, draft, _ = self.ask('Copy soup to Friday', model='test', providerOptIn=True, calendar=True)
        self.assertEqual(draft['actions'][0]['tool'],'add_meal')
        self.api(path,{'decision':'apply'})
        day = self.calendar()['2026-12-18']
        self.assertEqual(len(day),2)
        self.assertEqual(day[other]['name'],'Tea')
        self.assertEqual({item['name'] for item in day.values()},{'Soup','Tea'})
