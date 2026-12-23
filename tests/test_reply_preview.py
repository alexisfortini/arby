import json
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase

from app.core.reply_preview import current_preview, observe, publish


class PreviewTests(unittest.TestCase):
    def test_only_reply_text_and_no_storage_after_the_request(self):
        with publish('first', 'turn'):
            stream = observe('first', 'turn')
            self.assertIsNone(observe('other', 'turn'))
            self.assertIsNone(observe('first', 'other'))
            send = current_preview.get()
            send('{"reply":"Sli')
            self.assertEqual(json.loads(next(stream)), 'Sli')
            send('ce the 🍋","actions":[{"payload":"private"}],"chat_title":"Title"}')
            self.assertEqual(json.loads(next(stream)), 'ce the 🍋')
            self.assertEqual(list(observe('first', 'turn')), [])
        self.assertEqual(list(stream), [])
        self.assertIsNone(current_preview.get())
        self.assertIsNone(observe('first', 'turn'))

    def test_failure_clears_stream_without_exposing_other_fields(self):
        with self.assertRaises(RuntimeError):
            with publish('first', 'turn'):
                stream = observe('first', 'turn')
                current_preview.get()('{"actions":[{"reply":"not visible"}]}')
                raise RuntimeError()
        self.assertEqual(list(stream), [])
        self.assertIsNone(observe('first', 'turn'))
        self.assertIsNone(current_preview.get())

class PreviewRouteTests(KitchenTestCase):
    def test_read_only_observer_is_private_and_finishes_with_the_original_call(self):
        self.register()
        other = self.app.test_client()
        self.get('/login', other)
        self.register(client=other, email='other-preview@example.test')
        turn = uuid.uuid4().hex
        url = f'/api/conversations/turns/{turn}/preview'
        responses = []

        def generate(**kwargs):
            preview = current_preview.get()
            preview('{"reply":"Stir')
            # Separate requests must have independent Flask login contexts.
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertEqual(pool.submit(self.get, url, other).result().status_code, 204)
                responses.append(pool.submit(self.get, url).result())
            preview(' slowly.","actions":[],"chat_title":"Sauce technique"}')
            return {'reply':'Stir slowly.', 'actions':[], 'chat_title':'Sauce technique'}

        with patch.object(ModelManager, 'choose', return_value='fixture'), \
                patch.object(ModelManager, 'generate', side_effect=generate) as provider:
            result = self.api('/api/conversations/new/messages', {
                'request_id': turn, 'message':'How can I thicken the sauce?',
                'model_id':'fixture', 'context':{'history':False}, 'preview':True})
        self.assertEqual(result['title'], 'Sauce technique')
        response, = responses
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.mimetype, 'application/x-ndjson')
        self.assertEqual([json.loads(line) for line in response.data.splitlines()], ['Stir', ' slowly.'])
        self.assertEqual(self.get(url).status_code, 204)
        provider.assert_called_once()
