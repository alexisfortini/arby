"""A disconnected browser can check a turn without replaying its provider call."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import uuid

from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class ChatRecoveryTests(KitchenTestCase):
    def test_pin_preserves_history_and_resume_order(self):
        self.register()
        first = self.api('/api/conversations/new/messages', {'message': 'Make a lemonade'})
        second = self.api('/api/conversations/new/messages', {'message': 'One more idea'})
        url = '/api/conversations/' + first['id']
        with self.client.session_transaction() as session:
            headers = {'X-CSRF-Token': session['csrf_token']}

        def update(data):
            return self.client.patch(url, base_url=self.origin, headers=headers, json=data)

        self.assertEqual(update({'pinned': 'true'}).status_code, 400)
        self.assertEqual(update({'pinned': True, 'title': 'replacement'}).status_code, 400)
        self.assertTrue(update({'pinned': True}).get_json()['pinned'])
        rows = self.get('/api/conversations').get_json()
        self.assertEqual([row['id'] for row in rows], [second['id'], first['id']])
        self.assertEqual([row['pinned'] for row in rows], [False, True])
        self.assertEqual(self.get(url).get_json(), {**first, 'pinned': True})
        self.assertEqual(self.get('/api/quick-suggestions?resume=1').get_json()['conversation']['id'], second['id'])
        self.assertFalse(update({'pinned': False}).get_json()['pinned'])

    def test_navigation_and_duplicate_submit_during_generation(self):
        self.register()
        reader = self.app.test_client()
        with self.client.session_transaction() as source, reader.session_transaction() as destination:
            destination.update(source)
        started, finish = Event(), Event()

        def generate(**kwargs):
            started.set()
            finish.wait(timeout=10)
            return {'reply':'Ready to cook.', 'actions':[]}

        body = {'message':'How do I temper chocolate?', 'request_id':uuid.uuid4().hex}
        url = '/api/conversations/new/messages'
        check = '/api/conversations/turns/' + body['request_id']
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', side_effect=generate) as provider, \
                ThreadPoolExecutor(max_workers=1) as worker:
            post = worker.submit(self.api, url, body)
            try:
                self.assertTrue(started.wait(timeout=5))
                self.assertEqual(self.get(check, reader).get_json(), {'status':'pending'})
                duplicate = self.post(url, body, client=reader)
                self.assertEqual(duplicate.status_code, 202)
                # Another page can save an unrelated change while the turn runs.
                self.api('/api/kitchen/pantry', {'text':'Fresh oregano'}, client=reader)
            finally:
                finish.set()
            response = post.result(timeout=5)
            self.assertEqual(response, self.api(url, body))
            self.assertEqual(self.post(url, {**body, 'message':'Another question'}).status_code, 400)
            provider.assert_called_once()
        self.assertEqual(self.get(check).get_json(), {'status':'done', 'conversation':response})
        self.assertEqual(len(response['messages']), 2)
        self.assertEqual(len(self.get('/api/conversations').get_json()), 1)
        visitor = self.app.test_client()
        self.get('/login', visitor)
        self.register(visitor, email='visitor@example.test')
        self.assertEqual(self.get(check, visitor).get_json(), {'status':'missing'})

    def test_failed_request_does_not_create_an_empty_chat_or_retry_automatically(self):
        self.register()
        body = {'message':'How do I fold dough?', 'request_id':uuid.uuid4().hex}
        url = '/api/conversations/new/messages'
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', side_effect=ValueError('Timeout')) as provider:
            self.assertEqual(self.post(url, body).status_code, 400)
            self.assertEqual(self.post(url, body).status_code, 400)
            provider.assert_called_once()
        self.assertEqual(self.get('/api/conversations/turns/' + body['request_id']).get_json(), {'status':'failed'})
        self.assertEqual(self.get('/api/conversations').get_json(), [])

    def test_existing_empty_thread_and_followup_recovery(self):
        self.register()
        thread = self.post('/api/conversations').get_json()['id']
        body = {'message':'Add mint tea at noon', 'model_id':'builtin', 'request_id':uuid.uuid4().hex}
        first = self.api('/api/conversations/new/messages', body)
        self.assertEqual(first['id'], thread)
        followup = {**body, 'message':'Actually move it to tomorrow at 10 AM', 'request_id':uuid.uuid4().hex}
        url = '/api/conversations/' + thread + '/messages'
        final = self.api(url, followup)
        self.assertEqual(final['id'], thread)
        self.assertEqual(len(final['messages']), 4)
        self.assertEqual(self.api(url, followup), final)
        self.assertEqual(len(self.get('/api/conversations').get_json()), 1)
