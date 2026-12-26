"""Workspace search runs against disposable personal and shared kitchens."""
from datetime import date, timedelta
from unittest.mock import patch
import uuid

from app.core import storage
from app.core.households import Households

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class WorkspaceSearchTests(KitchenTestCase):
    endpoint = '/api/kitchen/search'

    def search(self, query, client=None):
        return self.api(self.endpoint, {'q': query}, client=client)['results']

    def test_authentication_query_bounds_and_cache(self):
        self.assertIn(self.post(self.endpoint, {'q': 'Tea'}).status_code, (302, 401))
        self.register()
        self.assertEqual(self.get(self.endpoint).status_code, 405)
        self.assertEqual(self.client.post(self.endpoint, json={'q': 'Tea'}, base_url=self.origin).status_code, 400)
        for body in ({'q': 'x' * 121}, {'q': []}, ['lemon']):
            self.assertEqual(self.post(self.endpoint, body).status_code, 400)
        for query in ('', '  ', '...'):
            self.assertEqual(self.search(query), [])
        response = self.post(self.endpoint, {'q': 'timers'})
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(response.get_json()['results'][0]['url'], '/cooking')

    def test_results_rank_and_link_visible_kitchen_data(self):
        root = self.state / 'users' / self.register()
        day = (date.today() + timedelta(days=2)).isoformat()
        meal = {'name': 'Lemon waffles', 'ingredients': ['Crème fraîche'], 'instructions': ['Whisk.']}
        storage.write_json(root / 'calendar.json', {day: {'lunch': meal, 'dinner': {**meal, 'completed': True}}})
        storage.write_json(root / 'cookbook.json', [{**meal, 'name': 'Crème fraîche', 'id': 'french', 'source': 'pdf'},
                                                   {**meal, 'id': 'dessert'}])
        storage.write_json(root / 'inventory.json', [{'id': 'dairy', 'item': 'Crème fraîche', 'quantity': 2, 'unit': 'cups'}])
        storage.write_json(root / 'custom_groceries.json', [{'id': 'sour', 'name': 'Crème fraîche dip'}])
        storage.write_json(root / 'history.json', [{'date': day, 'meals': [meal], 'feedback': 'Use sour cream'}])
        storage.write_json(root / 'conversations.json', [{
            'id': 'thread', 'title': 'Breakfast', 'messages': [
                {'role': 'user', 'id': 'a', 'content': 'Crème fraîche ideas?'},
                {'role': 'assistant', 'id': 'b', 'content': 'Serve with crème fraîche.'}]}])
        storage.write_text(root / 'ideas.txt', 'Crème fraîche with fresh fruit.')
        storage.write_json(root / 'preferences.json', {'long_term_preferences': 'Crème fraîche instead of yogurt'})
        with patch('app.core.model_manager.ModelManager.generate', side_effect=AssertionError()):
            hits = self.search(' creme FRAICHE ')
        self.assertEqual(hits[0]['title'], 'Crème fraîche')
        self.assertEqual(len({hit['id'] for hit in hits}), len(hits))
        for hit in hits:
            self.assertEqual(set(hit), {'id', 'kind', 'title', 'url', 'detail'})
            self.assertTrue(all(isinstance(value, str) for value in hit.values()))
            self.assertTrue(hit['url'].startswith('/'))
            self.assertTrue(hit['id'].startswith(hit['kind'] + ':'))
        links = {hit['url'] for hit in hits}
        self.assertTrue({'/pantry#item=dairy', '/plan/grocery#item=sour',
                         '/library/view/french', '/library/view/dessert', '/history#history=0',
                         '/ideas#ideas', '/ideas#long_term_preferences',
                         f'/calendar?date={day}&view=day#entry=lunch', f'/calendar?date={day}&view=day#entry=dinner',
                         f'/plan/cook?date={day}&key=lunch'} <= links)
        self.assertNotIn(f'/plan/cook?date={day}&key=dinner', links)
        self.assertEqual([hit['url'] for hit in hits if hit['kind'] == 'Chat'], ['/chat?id=thread#message=b'])
        self.assertEqual(self.search('breakfast')[0]['url'], '/chat?id=thread')
        self.assertTrue(any(hit['kind'] == 'Recipe' for hit in self.search('whisk waffles')))
        self.assertEqual(hits, self.search('Crème fraîche'))

    def test_viewer_scope_and_revocation(self):
        owner = self.register()
        visitor = self.app.test_client()
        self.get('/login', visitor)
        viewer = self.register(visitor, f'{uuid.uuid4().hex}@example.test')
        for member, who in ((owner, 'owner'), (viewer, 'viewer')):
            root = self.state / 'users' / member
            storage.write_json(root / 'conversations.json', [{'id': 'home', 'title': who + ' private'}])
            storage.write_json(root / 'preferences.json', {'long_term_preferences': who + ' personal',
                                                          'assistant_instructions': 'secretvalue',
                                                          'email_settings': {'password': 'secretvalue'}})
            storage.write_json(root / 'cookbook.json', [{'id': who, 'name': who + ' kitchen'}])
        storage.write_json(self.state / 'users' / viewer / f'conversations_{owner}.json',
                           [{'id': 'guest', 'title': 'viewer request', 'messages': [
                               {'role': 'system', 'content': 'secretvalue'}]}])
        homes = Households(self.home)
        token = homes.invite(owner, viewer, 'viewer', 'Weekends')
        self.assertEqual(self.post('/household', form={'action': 'accept', 'token': token}, client=visitor).status_code, 302)
        self.assertEqual([r['title'] for r in self.search('owner', visitor)], ['owner kitchen'])
        self.assertEqual({r['url'] for r in self.search('viewer', visitor)}, {'/chat?id=guest', '/ideas#long_term_preferences'})
        self.assertFalse(self.search('secretvalue', visitor))
        self.assertFalse(self.search('viewer'))
        homes.remove(owner, viewer)
        with visitor.session_transaction() as session:
            token = session['csrf_token']
        stale = visitor.post(self.endpoint, base_url=self.origin, json={'q': 'owner'},
                             headers={'X-CSRF-Token': token, 'X-RB-Kitchen': owner})
        self.assertEqual(stale.status_code, 409)
        self.assertFalse(self.search('owner', visitor))
        self.assertEqual(self.search('private', visitor)[0]['title'], 'viewer private')

    def test_limit_each_group_and_keep_strongest_late_match(self):
        root = self.state / 'users' / self.register()
        storage.write_json(root / 'cookbook.json', [{'id': 'exact', 'name': 'Oats'}] + [
            {'id': str(i), 'name': 'Breakfast ' + str(i), 'ingredients': ['oats']} for i in range(100)])
        hits = self.search('oats')
        self.assertEqual(hits[0]['url'], '/library/view/exact')
        self.assertEqual(len(hits), 8)

    def test_broad_matches_preserve_each_section_without_modifying_old_items(self):
        root = self.state / 'users' / self.register()
        names = ['Barley ' + str(i) for i in range(12)]
        meals = {str(i): {'name': name, 'ingredients': ['Barley']} for i, name in enumerate(names)}
        storage.write_json(root / 'calendar.json', {'2020-13-41': meals, date.today().isoformat(): meals})
        storage.write_json(root / 'cookbook.json', list(meals.values()))
        inventory = [{'item': name} for name in names]
        storage.write_json(root / 'inventory.json', inventory)
        storage.write_json(root / 'conversations.json', [{'id': str(i), 'title': name} for i, name in enumerate(names)])
        storage.write_text(root / 'ideas.txt', 'Try more barley dishes')
        with patch('app.core.backups.create', side_effect=AssertionError()):
            hits = self.search('barley')
        self.assertEqual(len(hits), 40)
        self.assertEqual({hit['kind'] for hit in hits}, {'Recipe', 'Plan', 'Cook', 'Pantry', 'Chat', 'Idea', 'Shop'})
        self.assertEqual(storage.read_json(root / 'inventory.json', []), inventory)

    def test_guest_search_isolated_from_another_guest(self):
        self.guest()
        self.add('Limeade')
        visitor = self.app.test_client()
        self.get('/login', visitor)
        self.guest(visitor)
        self.assertTrue(self.search('limeade'))
        self.assertFalse(self.search('limeade', visitor))
