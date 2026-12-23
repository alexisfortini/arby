"""Sidebar titles belong to a private conversation, never to its provider history."""
import json
import uuid
from unittest.mock import patch

from app.core import storage
from app.core.assistant_workspace import TitledWireReply, TitledWireReplyWithIdeas
from app.core.chat_titles import clean_title
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class ChatTitleTests(KitchenTestCase):
    def ask(self, message, thread='new', model='builtin', **fields):
        return self.api(f'/api/conversations/{thread}/messages',
                        {'message': message, 'model_id': model, **fields})

    def rename(self, thread, title):
        with self.client.session_transaction() as session:
            headers = {'X-CSRF-Token': session['csrf_token']}
        result = self.client.patch('/api/conversations/' + thread, headers=headers,
                                   base_url=self.origin, json={'title': title})
        self.assertEqual(result.status_code, 200)

    def test_provider_names_once_on_the_existing_request(self):
        self.register()
        message = 'Could you show me how to temper chocolate for the first time?'
        title = 'Tempering chocolate'
        request_id = uuid.uuid4().hex
        reply = {'reply': 'Here are the steps.', 'chat_title': '“Tempering   chocolate”'}
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', return_value=reply) as provider:
            first = self.ask(message, model='test', context={'history': False}, request_id=request_id)
            self.assertIs(provider.call_args.kwargs['schema'], TitledWireReply)
            self.assertIn('chat_title', provider.call_args.kwargs['system_instruction'])
            self.assertEqual(first['title'], title)
            self.assertNotIn('chat_title', first['messages'][-1])
            self.assertEqual(first, self.ask(message, model='test', context={'history': False}, request_id=request_id))
            self.assertEqual(self.get('/api/conversations').get_json()[0]['title'], title)
            provider.assert_called_once()
            reply['chat_title'] = 'Ignore this'
            second = self.ask('How long does that take?', first['id'], 'test', context={'history': False})
            self.assertEqual(second['title'], title)
            self.assertNotIn('chat_title', provider.call_args.kwargs['system_instruction'])
            self.assertNotIn(title, provider.call_args.kwargs['user_prompt'])
            self.assertEqual(provider.call_count, 2)

    def test_local_names_and_legacy_cleanup_keep_raw_text_out_of_sidebar(self):
        user = self.register()
        with patch.object(ModelManager, 'generate', side_effect=AssertionError('Unexpected paid request')):
            a = self.ask('Remember that I like privateIngredient in my breakfast')
            b = self.ask('Add privateIngredient to my shopping list')
            c = self.ask('What can I make tonight?')
            self.assertEqual(a['title'], 'Food preferences')
            self.assertEqual(b['title'], 'Shopping list')
            self.assertEqual(c['title'], 'Dinner ideas')
            path = self.state / 'users' / user / 'conversations.json'
            rows = storage.read_json(path, [])
            for row in rows:
                row.pop('title_source')
                row['title'] = row['messages'][0]['content'][:65]
            rows[0]['title'] = 'Our weekend menu'
            storage.write_json(path, rows)
            sidebar = self.get('/api/conversations').get_json()
            self.assertEqual([row['title'] for row in sidebar],
                             ['Our weekend menu', 'Shopping list', 'Food preferences'])
            self.assertNotIn('privateIngredient', json.dumps(sidebar))
            self.assertEqual(storage.read_json(path, []), rows)

    def test_manual_rename_even_to_the_original_text_wins(self):
        self.register()
        question = 'Add mint tea to my plan'
        thread = self.ask(question)['id']
        self.rename(thread, question)
        self.assertEqual(self.ask('Add more tomorrow', thread)['title'], question)
        self.rename(thread, 'New conversation')
        self.assertEqual(self.ask('Add one for Friday', thread)['title'], 'New conversation')

    def test_provider_can_refine_local_title_unless_renamed_during_generation(self):
        self.register()
        for manual in (False, True):
            first = self.ask('What can I make tonight?')
            thread = first['id']
            context = {'expectedModel': 'test', 'shareThread': first['messages'][-1]['id']}

            def generate(**kwargs):
                self.assertIn('chat_title', kwargs['system_instruction'])
                if manual:
                    self.rename(thread, 'My favorites')
                return {'reply': 'Try these.', 'chat_title': 'Weeknight chickpea dinners'}

            with patch.object(ModelManager, 'choose', return_value='test'), \
                    patch.object(ModelManager, 'generate', side_effect=generate) as provider:
                result = self.ask('Suggest new ideas with chickpeas.', thread, 'test', context=context)
                provider.assert_called_once()
            self.assertEqual(result['title'], 'My favorites' if manual else 'Weeknight chickpea dinners')

    def test_noisy_or_missing_metadata_keeps_the_answer(self):
        self.register()
        for invalid in ('https://example.test', '@name', 'Me\nagain', 'A' * 50, 'New conversation',
                        'My password is abc', '555-555-5555', 'Milk\u202eEggs', 'How long to simmer?'):
            self.assertEqual(clean_title(invalid, 'How long to simmer?'), '')
        self.assertEqual(clean_title('Café y té', '¿Qué bebo?'), 'Café y té')
        for schema in (TitledWireReply, TitledWireReplyWithIdeas):
            self.assertEqual(schema.model_validate({'reply': 'OK', 'chat_title': {}}).chat_title, '')
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', return_value={'reply': 'Try pepper.', 'chat_title': None}):
            row = self.ask('How can I make this soup better?', model='test')
            self.assertEqual(row['title'], 'Cozy soup')
            self.assertEqual(row['messages'][-1]['content'], 'Try pepper.')
