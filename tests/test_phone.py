"""Native shopping contract, including two kitchens and offline conflicts."""
import os
from unittest.mock import patch

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class PhoneTests(KitchenTestCase):
    url = '/api/kitchen/offline?days=custom'

    def test_scope_and_minimum_data_in_offline_snapshot(self):
        self.guest()
        self.api('/api/kitchen/shop', {'items': ['Rice', 'Tea']})
        offline = self.get(self.url).get_json()
        self.assertIn(offline['scope'].encode(), self.get('/plan/grocery').data)
        self.assertEqual(set(offline), {'scope', 'period', 'items', 'editable'})
        for item in offline['items']:
            self.assertEqual(set(item), {'name', 'version', 'checked', 'id'})
            item['checked'] = True
        other = self.app.test_client()
        self.get('/login', other)
        self.guest(other)
        self.assertNotEqual(offline['scope'], self.get(self.url, other).get_json()['scope'])
        body = {'scope': offline['scope'], 'changes': offline['items']}
        self.assertEqual(self.post(self.url, body, client=other).status_code, 400)
        updated = self.api(self.url, body)
        self.assertTrue(all(r['checked'] for r in updated['items']))
        self.assertEqual(updated, self.api(self.url, body))  # replay after lost network response
        self.assertFalse(self.get(self.url, other).get_json()['items'])
        self.assertEqual(self.get('/api/kitchen/offline?days=bogus').status_code, 400)

    def test_period_change_keeps_pending_checks_and_refreshes_selection(self):
        self.guest()
        self.api('/api/kitchen/shop', {'items': ['Oats']})
        saved = self.get('/api/kitchen/offline?days=14').get_json()
        self.assertEqual(saved['period'], '14')
        item = saved['items'][0]
        refreshed = self.api('/api/kitchen/offline?days=6', {'scope':saved['scope'],
            'changes':[dict(item, checked=True)]})
        self.assertEqual(refreshed['period'],'6')
        self.assertTrue(refreshed['items'][0]['checked'])
        self.assertEqual(refreshed['items'][0]['id'],item['id'])
        for period in ('0','2','6','14','all','custom'):
            record = self.get('/api/kitchen/offline?days='+period).get_json()
            self.assertEqual(record['period'],period)
            self.assertTrue(record['items'][0]['checked'])

    def test_offline_changes_apply_together_or_leave_newer_edits_untouched(self):
        self.guest()
        self.api('/api/kitchen/shop', {'items': ['Milk', 'Coconut']})
        saved = self.get(self.url).get_json()
        items = saved['items']
        self.api('/api/kitchen/shop', {'edit': items[-1]['id'], 'name': 'Lime'})
        updates = [{**item, 'checked': True} for item in items]
        stale = self.post(self.url, {'scope': saved['scope'], 'changes': updates})
        self.assertEqual(stale.status_code, 409)
        rows = self.get(self.url).get_json()['items']
        self.assertEqual(rows[-1]['name'], 'Lime')
        self.assertFalse(any(item['checked'] for item in rows))
        self.api('/api/kitchen/shop', {'ids': [items[0]['id']], 'checked': True})
        self.assertTrue(self.get(self.url).get_json()['items'][0]['checked'])

    def test_passkey_association_requires_explicit_valid_apple_identifier(self):
        path = '/.well-known/apple-app-site-association'
        with patch.dict(os.environ, ARBY_APPLE_APP_ID=''):
            self.assertEqual(self.get(path).status_code, 404)
        with patch.dict(os.environ, ARBY_APPLE_APP_ID='TEAMID1234.com.example.rb'):
            self.assertEqual(self.get(path).get_json(), {'webcredentials': {'apps': ['TEAMID1234.com.example.rb']}})
