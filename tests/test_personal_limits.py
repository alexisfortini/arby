"""Offline personal AI limit checks. Use isolated documents and fake network responses."""
import concurrent.futures
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from app.core import credentials, document_store
from app.core.allowance import PersonalLimitError, PersonalLimits
from app.core.model_manager import (
    AnthropicProvider, GeminiProvider, MAX_OUTPUT_TOKENS, ModelManager, OpenAIProvider,
)
from app.core.schemas import WeeklyPlan


class PersonalLimitTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {
            'ARBY_DATABASE': 'sqlite', 'K_SERVICE': '', 'ARBY_STATE_BUCKET': '',
            'ARBY_PREVIEW_CHANNEL': '', 'ARBY_ALLOW_ENV_KEYS': 'false',
            'ARBY_INCLUDED_PROVIDER': '', 'ARBY_MODEL_HOSTS': 'models.example.test',
        }))
        self.enterContext(patch.object(document_store, 'ROOT', self.home / 'state'))
        self.enterContext(patch.object(credentials, '_master', b'test-master'))
        self.enterContext(patch('socket.socket.connect', side_effect=AssertionError('Offline only')))
        self.day = self.enterContext(patch('app.core.allowance._utc_day', return_value='2030-03-30'))
        self.limits = PersonalLimits('tester')
        self.manager = ModelManager(base_dir=str(self.home), user_id='tester',
                                    user_keys={name: 'synthetic' for name in
                                               ('google', 'openai', 'anthropic', 'xai')})

    def test_utc_reset_preflight_lowering_and_pause(self):
        meter = self.limits
        initial = meter.status()
        self.assertEqual((initial['daily'], initial['monthly'], initial['left']), (10, 30, 10))
        meter.configure('3', '4')
        meter.check(3)
        self.assertEqual(meter.status()['used'], 0)
        meter.reserve(2)
        with self.assertRaises(PersonalLimitError):
            meter.check(2)
        meter.configure('1', '2')
        self.assertEqual(meter.status()['left'], 0)
        meter.configure('3', '4')
        self.assertEqual(meter.status()['left'], 1)
        meter.reserve()
        with self.assertRaisesRegex(PersonalLimitError, 'day'):
            meter.reserve()
        self.day.return_value = '2030-03-31'
        self.assertEqual(meter.status()['today'], 0)
        self.assertEqual(meter.status()['left'], 1)
        meter.reserve()
        with self.assertRaisesRegex(PersonalLimitError, 'month'):
            meter.reserve()
        self.day.return_value = '2030-04-01'
        self.assertEqual(meter.status()['used'], 0)
        self.assertEqual(meter.status()['left'], 3)
        meter.configure(0, 4)
        self.assertTrue(meter.status()['paused'])
        with self.assertRaisesRegex(PersonalLimitError, 'paused'):
            meter.reserve()
        meter.configure(2, 0)
        with self.assertRaisesRegex(PersonalLimitError, 'paused'):
            meter.reserve()

    def test_invalid_settings_counts_and_accounts_cannot_skip_limits(self):
        for invalid in ('', ' ', '1.5', '-1', '11', 11, 0.2, True, -1, None, {}, '９'):
            with self.assertRaises(PersonalLimitError):
                self.limits.configure(invalid, 30)
        for invalid in ('31', '1e3', '1.5', -1, False):
            with self.assertRaises(PersonalLimitError):
                self.limits.configure(1, invalid)
        for invalid in (0, -1, True, None, 1.5, '1', 11):
            with self.assertRaises(PersonalLimitError):
                self.limits.reserve(invalid)
        for invalid in ('trial-test', None, '', '../other'):
            with self.assertRaises(PersonalLimitError):
                PersonalLimits(invalid).reserve()
        self.assertEqual(self.limits.status()['left'], 10)

    def test_reservations_are_durable_atomic_and_per_member(self):
        self.limits.configure(2, 3)
        with document_store.atomic() as outer:
            self.limits.reserve()
            outer.failed = True
        self.assertEqual(self.limits.status()['used'], 1)

        def attempt(_):
            try:
                PersonalLimits('tester').reserve()
                return 1
            except PersonalLimitError:
                return 0

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            self.assertEqual(sum(executor.map(attempt, range(12))), 1)
        self.assertEqual(self.limits.status()['today'], 2)
        other = PersonalLimits('other')
        self.assertEqual(other.status()['left'], 10)
        other.reserve()
        self.assertEqual(self.limits.status()['used'], 2)

    def test_increasing_either_limit_requires_confirmation_even_after_a_conflict(self):
        limits = self.limits
        limits.configure('4', '10', allow_increase=False)
        for daily, monthly in [(5, 9), (3, 11)]:
            with self.assertRaisesRegex(PersonalLimitError, 'Confirm your password'):
                limits.configure(daily, monthly, allow_increase=False)
        commit = document_store.UnitOfWork.commit
        first = True

        def lower_from_another_tab(work):
            nonlocal first
            if first:
                first = False
                limits.configure(0, 0, allow_increase=False)
            return commit(work)

        with patch.object(document_store.UnitOfWork, 'commit', lower_from_another_tab):
            with self.assertRaisesRegex(PersonalLimitError, 'Confirm your password'):
                limits.configure('2', '5', allow_increase=False)
        self.assertTrue(limits.status()['paused'])
        self.assertEqual(limits.configure(3, 9, allow_increase=True)['left'], 3)

    def test_cloud_meter_requires_shared_storage_and_commits_before_provider(self):
        # Use the installed Google transaction decorator, without a live client.
        # The fake boundary implements the one reference used by this meter.
        self.enterContext(patch.dict(os.environ, {'K_SERVICE': 'test-cloud'}))
        with self.assertRaises(PersonalLimitError):
            self.limits.reserve()
        self.enterContext(patch.dict(os.environ, {'ARBY_DATABASE': 'firestore'}))
        fake = self.enterContext(patch.object(document_store, 'client')).return_value
        doc = fake.collection.return_value.document.return_value
        snapshot = doc.get.return_value
        snapshot.exists = False
        transaction = fake.transaction.return_value
        transaction._max_attempts = 3
        transaction._read_only = False

        def commit():
            reference, metadata = transaction.set.call_args.args
            self.assertIs(reference, doc)
            self.assertEqual(metadata['name'], self.limits.name)
            snapshot.exists = True
            snapshot.to_dict.return_value = metadata

        transaction._commit.side_effect = commit
        self.limits.configure(1, 2)
        with document_store.atomic() as abandoned:
            # Even a cached read in an abandoned request cannot reset limits.
            document_store.read(self.limits.name, lambda: None)
            self.limits.reserve()
            abandoned.failed = True
            with self.assertRaisesRegex(PersonalLimitError, 'day'):
                self.limits.reserve()
        self.assertEqual(transaction._commit.call_count, 2)
        self.assertEqual(self.limits.status()['used'], 1)
        self.assertTrue(any(call.kwargs.get('transaction') is transaction for call in doc.get.call_args_list))

    def test_conflicts_retry_only_before_an_attempt_and_storage_fails_closed(self):
        self.limits.configure(1, 2)
        model = self.manager
        with patch.object(model.providers['openai'], 'generate') as generation:
            for error in (document_store.WriteConflict('conflict'), TimeoutError('unknown result')):
                with patch.object(document_store.UnitOfWork, 'commit', side_effect=error) as commit:
                    with self.assertRaisesRegex(PersonalLimitError, 'could not be verified'):
                        model.generate('gpt-6-luna', 'instructions', 'request')
                    self.assertEqual(commit.call_count, 5 if isinstance(error, document_store.WriteConflict) else 1)
            for invalid in ('{}', 'bad json', 'null', '{"used":0}', None):
                document_store.write(self.limits.name, invalid)
                self.assertFalse(self.limits.status()['available'])
                with self.assertRaises(PersonalLimitError):
                    model.generate('gpt-6-luna', 'instructions', 'request')
                with self.assertRaises(PersonalLimitError):
                    self.limits.configure(10, 30)
            generation.assert_not_called()

    def test_each_provider_custom_model_and_other_kitchen_share_one_limit(self):
        manager = self.manager
        manager.add_custom_model('gpt-future', 'New ID', 'openai')
        manager.add_custom_model('other-model', 'Other', 'custom',
                                 'https://models.example.test/v1', 'credential')
        shared = ModelManager(user_id='tester', kitchen_id='other-kitchen',
                              base_dir=str(self.home), user_keys={'xai': 'replaced-key'})
        self.limits.configure(6, 10)
        with patch.object(GeminiProvider, 'generate', return_value={}) as google, \
             patch.object(OpenAIProvider, 'generate', return_value={}) as compatible, \
             patch.object(AnthropicProvider, 'generate', return_value={}) as anthropic:
            for model in ('gemini-3.5-flash-lite', 'gpt-6-luna', 'claude-haiku-5-5',
                          'grok-4.7', 'gpt-future', 'other-model'):
                manager.generate(model, 'instructions', 'Secret recipe')
            manager.restore_defaults()
            with self.assertRaises(PersonalLimitError):
                shared.generate('grok-4.7', 'instructions', 'Secret recipe')
            self.assertEqual((google.call_count, compatible.call_count, anthropic.call_count), (1, 4, 1))
        ledger = document_store.load(self.limits.name)[1]
        self.assertEqual(set(json.loads(ledger)), {'day', 'daily', 'monthly', 'today', 'used'})
        self.assertNotIn('credential', ledger)
        self.assertNotIn('Secret recipe', ledger)
        self.assertEqual(self.limits.status()['used'], 6)

    def test_tests_photos_pdf_uploads_and_provider_failures_consume_attempts(self):
        manager = self.manager
        model = 'gemini-3.5-flash-lite'
        provider = manager.providers['google']
        self.limits.configure(5, 10)
        provider.ping = Mock(side_effect=TimeoutError('never show this'))
        provider.generate = Mock(side_effect=TimeoutError('never show this'))
        provider.photo = Mock(return_value={})
        provider.document = Mock(return_value={})
        provider.upload_file = Mock(return_value={})
        self.assertEqual(manager.test_connection(model)[0], 'error')
        with self.assertRaises(ValueError) as failure:
            manager.generate(model, '', 'recipe')
        self.assertNotIn('never show this', str(failure.exception))
        manager.generate_image(model, 'read', b'photo', WeeklyPlan)
        manager.generate_pdf(model, 'read', b'%PDF-', WeeklyPlan)
        path = self.home / 'photo.jpg'
        path.write_bytes(b'image')
        manager.upload_file(model, path)
        self.assertEqual(self.limits.status()['used'], 5)
        with self.assertRaises(PersonalLimitError):
            manager.test_connection(model)
        with self.assertRaises(PersonalLimitError):
            manager.generate_image(model, '', b'img', WeeklyPlan)
        with self.assertRaises(PersonalLimitError):
            manager.generate_pdf(model, '', b'pdf', WeeklyPlan)
        with self.assertRaises(PersonalLimitError):
            manager.upload_file(model, path)
        for call in (provider.ping, provider.generate, provider.photo, provider.document, provider.upload_file):
            self.assertEqual(call.call_count, 1)

    def test_payload_limits_apply_before_reservation(self):
        manager = self.manager
        model = 'gemini-3.5-flash-lite'
        with self.assertRaises(ValueError):
            manager.generate(model, 'x', 'é' * 48000)
        with self.assertRaises(ValueError):
            manager.generate_image(model, '', b'a' * 6_000_001, WeeklyPlan)
        with self.assertRaises(ValueError):
            manager.generate_pdf(model, '', b'a' * 10_000_001, WeeklyPlan)
        self.assertEqual(self.limits.status()['used'], 0)

    def test_google_ping_reserves_once_and_preserves_limit_errors(self):
        import httpx

        def send(client, request, **kwargs):
            return httpx.Response(200, request=request, json={
                'candidates': [{'content': {'parts': [{'text': 'OK'}], 'role': 'model'}}],
            })

        manager = self.manager
        model = 'gemini-3.5-flash-lite'
        self.addCleanup(manager.providers['google'].client.close)
        self.limits.configure(1, 2)
        with patch.object(httpx.Client, 'send', autospec=True, side_effect=send) as network:
            self.assertEqual(manager.test_connection(model), ('ok', 'Connected'))
            with self.assertRaisesRegex(PersonalLimitError, 'Personal AI limit'):
                manager.test_connection(model)
            self.limits.configure(0, 2)
            with self.assertRaisesRegex(PersonalLimitError, 'paused'):
                manager.test_connection(model)
            self.assertEqual(network.call_count, 1)
            payload = json.loads(network.call_args.args[1].content)
            self.assertEqual(payload['generationConfig']['maxOutputTokens'], 16)
            self.assertEqual(self.limits.status()['used'], 1)

    def test_real_sdks_do_not_repeat_or_redirect_bounded_requests(self):
        import httpx
        import httpx2
        cases = [
            ('google', 'gemini-3.5-flash-lite', httpx, 'generativelanguage.googleapis.com'),
            ('openai', 'gpt-6-luna', httpx, 'api.openai.com'),
            ('anthropic', 'claude-haiku-5-5', httpx2, 'api.anthropic.com'),
            ('xai', 'grok-4.7', httpx, 'api.x.ai'),
        ]
        for provider, model, library, host in cases:
            self.addCleanup(self.manager.providers[provider].client.close)
            for code in (503, 307):
                with self.subTest(provider=provider, code=code):
                    def send(client, request):
                        return library.Response(code, request=request,
                            headers={'Location': 'https://untrusted.example.test/'},
                            json={'error': {'code': code, 'message': 'Offline fixture'}})

                    with patch.object(library.HTTPTransport, 'handle_request', autospec=True,
                                      side_effect=send) as network:
                        with self.assertRaises(ValueError):
                            self.manager.generate(model, 'short', 'test')
                        self.assertEqual(network.call_count, 1)
                        request = network.call_args.args[1]
                        self.assertEqual(request.url.host, host)
                        payload = json.loads(request.content)
                        if provider == 'google':
                            maximum = payload['generationConfig']['maxOutputTokens']
                        else:
                            maximum = (payload.get('max_completion_tokens') or payload.get('max_tokens')
                                       or payload['max_output_tokens'])
                        self.assertEqual(maximum, MAX_OUTPUT_TOKENS)
        self.assertEqual(self.limits.status()['used'], 8)
