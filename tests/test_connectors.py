"""Offline contract tests. No credentials and no outbound shopping or catalog requests."""
import json
import os
from unittest.mock import patch

from app.core import storage
from app.web import connectors as api

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class ConnectorTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, {
            'ARBY_CONNECTOR_DAILY_LIMIT': '2', 'INSTACART_ENV': 'development',
            'INSTACART_API_KEY': 'test-groceries', 'SPOONACULAR_API_KEY': 'test-search',
            'SPOONACULAR_APPROVED': 'false', 'THEMEALDB_API_KEY': '',
        })
        env.start()
        self.addCleanup(env.stop)
        request = patch.object(api, '_request')
        self.request = request.start()
        self.addCleanup(request.stop)

    def test_trial_allows_only_public_developer_search(self):
        self.guest()
        self.request.return_value = {'meals': [
            None, {'strMeal': [], 'idMeal': '1'}, {'strMeal': 'Test', 'idMeal': 12, 'strMealThumb': {}},
            {'strMeal': 'Rice with lemon', 'idMeal': '777', 'strIngredient1': 'Rice',
             'strMeasure1': '2 cups ', 'strIngredient3': 'Lemon', 'strInstructions': 'Rinse.\n\nBoil.',
             'strMealThumb': 'https://example.test/external.png'}]}
        search = '/api/connectors/recipes'
        result = self.api(search, {'query': 'rice & lemon'})
        self.assertEqual(len(result['recipes']), 1)
        card = result['recipes'][0]
        self.assertEqual(card['source'], 'TheMealDB')
        self.assertIn('themealdb.com/meal/777-', card['source_url'])
        self.assertIsNone(card['image_url'])
        self.assertEqual(card['ingredients'], ['2 cups Rice', 'Lemon'])
        self.assertEqual(card['instructions'], ['Rinse.', 'Boil.'])
        self.request.assert_called_once_with('www.themealdb.com', '/api/json/v1/1/search.php?s=rice+%26+lemon')
        with patch.dict(os.environ, THEMEALDB_API_KEY='paid', SPOONACULAR_APPROVED='true'):
            self.assertEqual(self.post(search, {'query': 'rice'}).status_code, 400)
            self.assertEqual(self.post(search, {'query': 'rice', 'provider': 'spoonacular'}).status_code, 400)
            self.assertEqual(self.post('/api/connectors/instacart', {'ids': ['milk']}).status_code, 400)
        self.request.assert_called_once()
        with patch.dict(os.environ, ARBY_ENV='production', THEMEALDB_API_KEY='1'):
            self.assertFalse(api.search_enabled())
        with patch.dict(os.environ, K_SERVICE='hosted'):
            self.assertFalse(api.search_enabled())
            self.assertFalse(api.instacart_enabled())

    def test_partner_discovery_requires_approval_and_keeps_attribution_only(self):
        identity = self.register()
        search = '/api/connectors/recipes'
        body = {'query': 'mocha', 'provider': 'spoonacular'}
        self.assertEqual(self.post(search, body).status_code, 400)
        self.request.assert_not_called()
        self.request.return_value = {'results': [
            {'title': 'Coffee', 'sourceUrl': 'https://example.test/no-attribution'},
            {'title': 'Bad link', 'sourceUrl': 'bad', 'sourceName': 'Test'},
            {'title': 'Mocha', 'sourceUrl': 'https://example.test/mocha', 'sourceName': 'Test',
             'instructions': 'Unlicensed', 'image': 'https://example.test/food.jpg'}]}
        with patch.dict(os.environ, SPOONACULAR_APPROVED='true'):
            row = self.api(search, body)['recipes']
            self.assertEqual(row, [{'name': 'Mocha', 'source_url': 'https://example.test/mocha',
                                    'attribution': 'Test', 'link_only': True}])
            self.assertEqual(self.request.call_args.kwargs, {'api_key': 'test-search'})
            self.assertNotIn('test-search', self.request.call_args.args[1])
            self.api(search, body)
            self.assertEqual(self.post(search, body).status_code, 400)
            self.assertEqual(self.request.call_count, 2)
        self.assertNotIn('mocha', json.dumps(self.export()).lower())
        calls = storage.read_json(self.state / 'users' / identity / 'connector_calls.json', {})
        self.assertEqual(set(calls), {'day', 'spoonacular'})
        self.assertEqual(calls['spoonacular'], 2)

    def test_instacart_payload_includes_only_unchecked_selected_items_and_reuses_link(self):
        identity = self.register()
        rows = [{'id': 'a', 'name': '1½ cups rice', 'checked': False},
                {'id': 'b', 'name': 'Private ingredient', 'checked': False},
                {'id': 'c', 'name': 'Already bought', 'checked': True},
                {'id': 'd', 'name': 'three limes', 'checked': False}]
        path = '/api/connectors/instacart'
        self.request.return_value = {'products_link_url': 'https://www.instacart.com/store/test'}
        with patch.object(api, '_shopping', return_value=rows):
            for ids in [[], ['c'], ['a', 'missing'], ['d', 'c'], [{}], ['a'] * 201]:
                self.assertEqual(self.post(path, {'ids': ids}).status_code, 400)
            self.request.assert_not_called()
            body = {'ids': ['a', 'd'], 'items': ['extra']}
            url = self.api(path, body)['url']
            host, endpoint, payload, key = self.request.call_args.args
            self.assertEqual((host, endpoint, key), ('connect.dev.instacart.tools',
                             '/idp/v1/products/products_link', 'test-groceries'))
            self.assertEqual(payload['expires_in'], 7)
            self.assertEqual(payload['link_type'], 'shopping_list')
            self.assertEqual(payload['line_items'], [
                {'name': 'rice', 'display_text': '1½ cups rice',
                 'line_item_measurements': [{'quantity': 1.5, 'unit': 'cup'}]},
                {'name': 'limes', 'display_text': 'three limes',
                 'line_item_measurements': [{'quantity': 3, 'unit': 'each'}]}])
            self.assertNotIn(identity, json.dumps(payload))
            self.assertEqual(self.api(path, {'ids': ['d', 'a']})['url'], url)
            self.request.assert_called_once()
            rows[0]['checked'] = True
            self.assertEqual(self.post(path, body).status_code, 400)
            self.request.assert_called_once()
            rows[0]['checked'] = False
            cache = self.state / 'users' / identity / f'instacart_{identity}.json'
            cached = storage.read_json(cache, {})
            self.assertEqual(set(cached), {'hash', 'until', 'url'})
            storage.write_json(cache, {**cached, 'until': 1})
            self.api(path, body)
            self.assertEqual(self.request.call_count, 2)
        self.assertNotIn('instacart.com/store/test', json.dumps(self.export()))

    def test_instacart_rejects_unexpected_links_and_keeps_real_list(self):
        self.register()
        self.api('/api/kitchen/shop', {'items': ['3 eggs', '4 limes']})
        rows = self.export()['data']['custom_groceries.json']
        with patch.dict(os.environ, INSTACART_ENV='production', ARBY_CONNECTOR_DAILY_LIMIT='15'):
            for link in [None, 'https://example.test/list', 'http://www.instacart.com/list',
                         'https://www.instacart.com:bad/list', 'https://connect.dev.instacart.tools/list']:
                self.request.return_value = {'products_link_url': link}
                response = self.post('/api/connectors/instacart', {'ids': [rows[0]['id']]})
                self.assertEqual(response.status_code, 400)
                self.assertNotIn('test-groceries', response.get_data(as_text=True))
                self.assertEqual(self.request.call_args.args[0], 'connect.instacart.com')
        self.assertEqual(rows, self.export()['data']['custom_groceries.json'])
