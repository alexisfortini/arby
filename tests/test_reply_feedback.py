"""Per-answer ratings belong to the private thread. Only sponsored counts leave it."""
import json
from unittest.mock import patch

from app.core.assistant_workspace import beta_feedback_summary
from app.core.model_manager import ModelManager, recipient_id
from app.core.storage import read_json

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class ReplyFeedbackTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.register()
        self.accounts = [{'user': self.server.user_manager.get_user(self.user), 'invited': True}]

    @staticmethod
    def url(chat, index=-1):
        return f"/api/conversations/{chat['id']}/messages/{chat['messages'][index]['id']}/rating"

    def ask(self, model='builtin', provider='google', text='How do I keep my basil fresh?', thread='new', **context):
        with patch('app.core.model_manager.Allowance') as allowance:
            included = model.startswith('arby-included')
            allowance.return_value.consented.return_value = included
            if included:
                actual = 'gemini-helium' if model == 'arby-included' else model.split(':', 2)[2]
                allowance.return_value.invitation = 'test'
                allowance.return_value.sponsored_models = {model: (actual, provider, actual)}
                context['expectedRecipient'] = recipient_id(provider, actual, 'included')
            elif model != 'builtin':
                context['expectedRecipient'] = recipient_id(provider, model)
            return self.api(f'/api/conversations/{thread}/messages', dict(
                message=text, model_id=model, context=dict(providerOptIn=True, **context)))

    def test_votes_do_not_reorder_or_requery_and_cannot_be_forged(self):
        first = self.ask()
        second = self.ask()
        index = self.get('/api/conversations').get_json()
        path = self.url(first)
        with patch.object(ModelManager, 'generate', side_effect=AssertionError('Unexpected generation')):
            for vote in ('up', 'up', 'down', None, None):
                self.assertEqual(self.api(path, {'rating': vote}), {'rating': vote})
                opened = self.get('/api/conversations/' + first['id']).get_json()
                self.assertEqual(opened['messages'][-1].get('rating'), vote)
                self.assertEqual(self.get('/api/conversations').get_json(), index)
        for payload in ({}, {'rating': 'yes'}, {'rating': 1}, {'rating': ['up']},
                        {'rating': 'up', 'model': 'gemini-helium'}):
            self.assertEqual(self.post(path, payload).status_code, 400)
        for invalid in (self.url(first, 0), path.replace(first['id'], second['id'])):
            self.assertEqual(self.post(invalid, {'rating': 'up'}).status_code, 400)
        other = self.app.test_client()
        self.get('/login', other)
        self.register(client=other, email='second@example.test')
        self.assertEqual(self.post(path, {'rating': 'up'}, client=other).status_code, 400)
        self.assertEqual(beta_feedback_summary(self.accounts), [])

    def test_only_sponsored_generations_count_and_deleting_chat_removes_vote(self):
        with patch.object(ModelManager, 'generate', return_value={'reply': 'Keep the stems in water.'}) as send:
            paid = self.ask('arby-included', live=True, typedEffort='high')
            self.assertEqual(send.call_args.kwargs['effort'], 'low')
            self.assertEqual(paid['messages'][-1]['typed_effort'], 'high')
            local = self.ask('arby-included', text='Remember I like basil.')
            self.assertEqual(local['messages'][-1]['answered_by']['provider'], 'builtin')
            self.post('/settings', form={'permission': 'google', 'gemini_key': 'AIza-local-fixture'})
            personal = self.ask('gemini-helium')
            for chat in (paid, personal, local, paid):
                self.api(self.url(chat), {'rating': 'up'})
            self.assertEqual(send.call_count, 2)
        self.assertEqual(beta_feedback_summary(self.accounts), [
            dict(provider='Google', model='gemini-helium', up=1, down=0)])
        self.api(self.url(paid), {'rating': 'down'})
        counts = read_json(self.state / 'users' / self.user / 'beta_reply_counts.json', [])
        self.assertEqual(counts, [dict(provider='google', model='gemini-helium', up=0, down=1)])
        self.api(self.url(paid), {'rating': None})
        self.assertEqual(beta_feedback_summary(self.accounts), [])
        self.api(self.url(paid), {'rating': 'up'})
        with self.client.session_transaction() as session:
            headers = {'X-CSRF-Token': session['csrf_token']}
        deleted = self.client.delete('/api/conversations/' + paid['id'], headers=headers, base_url=self.origin)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(beta_feedback_summary(self.accounts), [])

    def test_no_feedback_sent_to_model_or_lost_on_follow_up(self):
        with patch.object(ModelManager, 'generate', return_value={'reply': 'Try a glass of water.'}) as send:
            chat = self.ask('arby-included')
            self.api(self.url(chat), {'rating': 'down'})
            updated = self.ask('arby-included', text='How often do I replace it?', thread=chat['id'])
            self.assertEqual(updated['messages'][1]['rating'], 'down')
            history = json.loads(send.call_args.kwargs['user_prompt'])['conversation']
            self.assertNotIn('rating', history[-1])
            self.assertNotIn('answered_by', history[-1])
            self.assertEqual(send.call_count, 2)

    def test_owner_summary_combines_current_testers_without_opening_chats(self):
        with patch.object(ModelManager, 'generate', return_value={'reply': 'Try a glass of water.'}):
            self.api(self.url(self.ask('arby-included')), {'rating': 'up'})
            self.client = self.app.test_client()
            self.get('/login')
            member = self.register(email='another-tester@example.test')
            self.accounts.append({'user': self.server.user_manager.get_user(member), 'invited': True})
            self.api(self.url(self.ask('arby-included')), {'rating': 'down'})
        with patch('app.core.assistant_workspace.read_json', side_effect=AssertionError('Private chat read')):
            self.assertEqual(beta_feedback_summary(self.accounts), [
                dict(provider='Google', model='gemini-helium', up=1, down=1)])
            self.accounts[1]['invited'] = False
            self.assertEqual(beta_feedback_summary(self.accounts), [
                dict(provider='Google', model='gemini-helium', up=1, down=0)])

    def test_distinct_providers_are_attributed_to_the_answer_not_current_choice(self):
        models = [('google', 'Google', 'gemini-4-neon'), ('openai', 'OpenAI', 'gpt-6.2-sol'),
                  ('anthropic', 'Anthropic', 'claude-sonnet-5-5'), ('xai', 'xAI', 'grok-4.7')]
        with patch.object(ModelManager, 'generate', return_value={'reply': 'Keep the stems in water.'}) as send:
            replies = [self.ask(f'arby-included:{provider}:{model}', provider, live=True)
                       for provider, _, model in models]
            for reply in replies:
                self.assertEqual(reply['messages'][-1]['effort'], 'medium')
                self.api(self.url(reply), {'rating': 'up'})
            self.assertEqual(send.call_count, len(models))
        self.assertCountEqual(beta_feedback_summary(self.accounts),
                              [dict(provider=name, model=model, up=1, down=0) for _, name, model in models])
