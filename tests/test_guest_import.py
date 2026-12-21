"""Adding work to an existing account requires review, including on shared devices."""
from unittest.mock import patch

from app.core import trial, guest_import

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class GuestImportTests(KitchenTestCase):
    def guest(self):
        self.get('/login')
        return super().guest()

    def sign_in(self):
        self.get('/login')
        response = self.post('/login', form={'email': self.email, 'password': self.password})
        self.assertEqual(response.status_code, 302, response.data[:80])
        return self.get('/')

    def test_review_then_append_same_day_and_relink_identical_recipe(self):
        owner = self.register()
        original = self.api('/api/kitchen/recipe', {'starter': 'toast'})['id']
        self.add()
        self.api('/api/kitchen/pantry', {'text': 'Bananas'})
        before = self.calendar()
        self.post('/logout', form={})
        guest = self.guest()
        duplicate = self.api('/api/kitchen/recipe', {'starter': 'toast'})['id']
        self.assertNotEqual(original, duplicate)
        self.add(recipe_id=duplicate)
        self.add()
        self.add()
        self.api('/api/kitchen/pantry', {'text': 'Apples'})
        self.api('/api/kitchen/shop', {'items': ['A jar of jam']})
        meals = self.calendar()[self.day]
        key, meal = next((k, m) for k, m in meals.items() if m.get('recipe_id') == duplicate)
        checked = self.server.meal_item_key(dict(meal, date=self.day, meal_type=key), 0)
        self.api('/api/plan/grocery/toggle_meal', {'id': checked})
        self.assertIn(b'Save your guest items', self.sign_in().data)
        self.assertFalse(trial.active(guest))
        self.assertIsNone(trial.offer(guest, 'other-account'))
        self.assertEqual(trial.offer(guest, owner)['calendar.json']['count'], 3)
        self.assertEqual(self.calendar(), before)
        form = {'items': ['calendar.json', 'cookbook.json', 'custom_groceries.json'], 'next': '/calendar'}
        response = self.post('/guest/save', form=form)
        self.assertEqual(response.location, '/calendar')
        self.assertIsNone(trial.offer(guest, owner))
        self.assertEqual(self.post('/guest/save', form=form).status_code, 400)
        data = self.export()['data']
        self.assertEqual(len(data['calendar.json'][self.day]), 4)
        self.assertEqual(len(data['cookbook.json']), 1)
        self.assertEqual(len(data['inventory.json']), 1)
        self.assertEqual(len(data['custom_groceries.json']), 1)
        self.assertEqual(data['inventory.json'][0]['item'].casefold(), 'bananas')
        key2, meal2 = next((k,m) for k,m in data['calendar.json'][self.day].items() if m.get('recipe_id'))
        self.assertEqual(meal2['recipe_id'], original)
        self.assertNotEqual(key, key2)
        self.assertEqual(data['kitchen_progress.json']['checked_groceries'],
                         [self.server.meal_item_key(dict(meal2, date=self.day, meal_type=key2), 0)])
        self.assertIn(b'Before saving guest items', self.get('/settings/backups').data)

    def test_failed_write_preserves_offer_no_cross_account_pickup_or_overwrite(self):
        owner = self.register()
        self.post('/logout', form={})
        guest = self.guest()
        self.add('Guest tea')
        self.api('/api/kitchen/shop', {'items': ['Jam']})
        self.sign_in()
        form = {'items': ['calendar.json', 'custom_groceries.json']}
        with self.assertRaises(ValueError):
            with trial.pickup(guest, 'another'):
                self.fail('wrong destination')
        self.assertEqual(self.post('/guest/save', form={'items': ['preferences.json']}).status_code, 400)
        with self.assertRaisesRegex(ValueError, 'test rollback'):
            with trial.pickup(guest, owner):
                with self.assertRaisesRegex(ValueError, 'already being saved'):
                    with trial.pickup(guest, owner):
                        self.fail('second pickup')
                raise ValueError('test rollback')
        with patch.object(guest_import, 'write_json', side_effect=ValueError('interrupted')):
            self.assertEqual(self.post('/guest/save', form=form).status_code, 400)
        self.assertFalse(self.calendar())
        self.assertTrue(trial.offer(guest, owner))
        self.assertEqual(self.post('/guest/save', form=form).status_code, 302)
        self.assertEqual(len(self.calendar()[self.day]), 1)
        self.assertNotIn(guest, trial._sessions)

    def test_discard_sign_out_and_empty_guest(self):
        self.register()
        for action in ('discard', 'logout', 'empty'):
            self.get('/login')
            self.post('/logout', form={})
            guest = self.guest()
            if action != 'empty':
                self.add()
            response = self.sign_in()
            self.assertEqual(b'Save your guest items' in response.data, action != 'empty')
            if action == 'logout':
                self.post('/logout', form={})
                self.sign_in()
            elif action == 'discard':
                self.assertEqual(self.post('/guest/save', form={'action': 'discard'}).status_code, 302)
            self.assertFalse(self.calendar())
            self.assertNotIn(guest, trial._sessions)
