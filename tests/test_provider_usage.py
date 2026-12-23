"""Sponsored accounting through the installed SDKs using offline HTTP fixtures."""
import json
import unittest
from unittest.mock import Mock, patch

import httpx
import httpx2

from app.core.model_catalog import HELIUM_ID
from app.core.model_manager import AnthropicProvider, GeminiProvider, OpenAIProvider, ProviderOutputError
from app.core.reply_preview import current_preview
if __package__:
    from .test_providers import KEY, WIRE, WireReply, stream_events
else:
    from test_providers import KEY, WIRE, WireReply, stream_events


MODELS = {'google': HELIUM_ID, 'openai': 'gpt-6.2-sol',
          'anthropic': 'claude-sonnet-5-5', 'xai': 'grok-4.3'}


def response(provider, text):
    # All four report the same 100 input (20 cached) and 15 output (5 thinking).
    if provider == 'google':
        return {'candidates': [{'content': {'parts': [{'text': text}], 'role': 'model'}, 'finishReason': 'STOP'}],
                'usageMetadata': {'promptTokenCount': 100, 'cachedContentTokenCount': 20,
                                  'candidatesTokenCount': 10, 'thoughtsTokenCount': 5, 'totalTokenCount': 115}}
    if provider == 'openai':
        return {'id': 'resp_test', 'created_at': 1763000000, 'object': 'response', 'model': MODELS[provider],
                'output': [{'type': 'message', 'id': 'msg_test', 'role': 'assistant', 'status': 'completed',
                            'content': [{'type': 'output_text', 'text': text, 'annotations': []}]}],
                'status': 'completed', 'parallel_tool_calls': False, 'tool_choice': 'auto', 'tools': [],
                'usage': {'input_tokens': 100, 'input_tokens_details': {'cached_tokens': 20, 'cache_write_tokens': 0},
                          'output_tokens': 15, 'output_tokens_details': {'reasoning_tokens': 5}, 'total_tokens': 115}}
    if provider == 'anthropic':
        return {'id': 'msg_test', 'type': 'message', 'role': 'assistant', 'model': MODELS[provider],
                'content': [{'type': 'text', 'text': text}], 'stop_reason': 'end_turn', 'stop_sequence': None,
                'usage': {'input_tokens': 80, 'cache_read_input_tokens': 20, 'cache_creation_input_tokens': 0,
                          'output_tokens': 15, 'output_tokens_details': {'thinking_tokens': 5}}}
    return {'id': 'cmpl_test', 'created': 1763000000, 'object': 'chat.completion', 'model': MODELS[provider],
            'choices': [{'message': {'role': 'assistant', 'content': text}, 'index': 0, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 100, 'prompt_tokens_details': {'cached_tokens': 20},
                      'completion_tokens': 10, 'completion_tokens_details': {'reasoning_tokens': 5},
                      'total_tokens': 115}}


class ProviderUsageTests(unittest.TestCase):
    def adapter(self, name, mode='normal'):
        transport = httpx2 if name == 'anthropic' else httpx
        self.calls = []

        def send(request):
            self.calls.append(json.loads(request.content))
            if mode == 'error':
                return transport.Response(503, json={'error': {'message': 'offline', 'code': 503}})
            text = json.dumps(WIRE)
            if mode == 'length':
                text = text[:20]  # Every automatic JSON parser would reject this.
            data = response(name, text)
            if mode == 'length':
                if name == 'google':
                    data['candidates'][0]['finishReason'] = 'MAX_TOKENS'
                elif name == 'openai':
                    data.update(status='incomplete', incomplete_details={'reason': 'max_output_tokens'})
                elif name == 'anthropic':
                    data['stop_reason'] = 'max_tokens'
                else:
                    data['choices'][0]['finish_reason'] = 'length'
            if mode == 'continuation':
                data['candidates'][0].update(finishReason='CONTINUATION', continuationToken='YQ==')
            if mode == 'excess':
                data['usageMetadata'].update(candidatesTokenCount=4096, totalTokenCount=4201)
            if mode == 'anomaly':
                if name == 'google':
                    data['usageMetadata']['totalTokenCount'] = 110
                elif name == 'openai':
                    data['usage']['input_tokens_details']['cache_write_tokens'] = 5
                elif name == 'anthropic':
                    data['usage']['cache_creation_input_tokens'] = 5
                else:
                    data['usage']['prompt_tokens_details']['cached_tokens'] = 101
            if mode == 'missing':
                data.pop('usageMetadata' if name == 'google' else 'usage')
            if not self.calls[-1].get('stream') and ':streamGenerateContent' not in request.url.path:
                return transport.Response(200, json=data)
            events = list(stream_events(name, data, text))
            if mode == 'length':
                if name == 'google':
                    events[-1]['candidates'][0]['finishReason'] = 'MAX_TOKENS'
                elif name == 'openai':
                    events[-1]['type'] = 'response.incomplete'
                elif name == 'anthropic':
                    events[-2]['delta']['stop_reason'] = 'max_tokens'
                else:
                    events[-1]['choices'][0]['finish_reason'] = 'length'
            if name == 'google':
                events[0]['usageMetadata'] = {'promptTokenCount': 100, 'candidatesTokenCount': 3, 'totalTokenCount': 103}
                events[-1]['usageMetadata'] = data['usageMetadata']
            elif name == 'anthropic':
                events[0]['message']['usage']['output_tokens'] = 1
            elif name == 'xai':
                for event in events:
                    event.pop('usage')
                events.append({**events[-1], 'choices': [], 'usage': data['usage']})
            if mode == 'interrupted':
                events.pop()
            wire = ''
            for index, event in enumerate(events):
                if name == 'anthropic':
                    wire += 'event: ' + event['type'] + '\n'
                if name == 'openai':
                    event['sequence_number'] = index
                wire += 'data: ' + json.dumps(event) + '\n\n'
            return transport.Response(200, content=wire.encode(), headers={'content-type': 'text/event-stream'})

        provider = {'google': GeminiProvider(KEY), 'openai': OpenAIProvider(KEY),
                    'anthropic': AnthropicProvider(KEY), 'xai': OpenAIProvider(KEY, 'https://api.x.ai/v1')}[name]
        with patch.object(transport.Client, '_init_transport', return_value=transport.MockTransport(send)):
            self.addCleanup(provider.client.close)
        provider.usage_callback = Mock()
        provider.output_limit = 700
        return provider

    def generate(self, provider, name, method):
        token = current_preview.set(Mock() if method == 'stream' else None)
        try:
            if method == 'photo':
                return provider.photo(MODELS[name], 'recipe', b'jpeg', WireReply)
            if method == 'plain':
                return json.loads(provider.simple_generate(MODELS[name], 'instructions', 'tea'))
            return provider.generate(MODELS[name], 'instructions', 'tea', schema=WireReply, effort='medium')
        finally:
            current_preview.reset(token)

    def test_usage_and_limits_on_every_path(self):
        for name in MODELS:
            provider = self.adapter(name)
            for method in ('plain', 'structured', 'photo', 'stream'):
                with self.subTest(provider=name, method=method):
                    provider.usage_callback.reset_mock()
                    self.assertEqual(self.generate(provider, name, method), WIRE)
                    provider.usage_callback.assert_called_once_with(input_tokens=100, output_tokens=15, cached_tokens=20)
                    body = self.calls[-1]
                    if name == 'google':
                        self.assertEqual(body['generationConfig']['maxOutputTokens'], 700)
                        self.assertEqual(body['cacheControl'], {'mode': 'OFF'})
                        self.assertIn('thinkingConfig', body['generationConfig'])
                    elif name == 'openai':
                        self.assertEqual(body['max_output_tokens'], 700)
                        self.assertEqual(body['service_tier'], 'default')
                        self.assertEqual(body['prompt_cache_options'], {'mode': 'explicit'})
                    elif name == 'xai':
                        self.assertEqual(body['max_completion_tokens'], 700)
                        self.assertEqual(body['reasoning_effort'], 'none')
                        if method == 'stream':
                            self.assertTrue(body['stream_options']['include_usage'])
                    else:
                        self.assertEqual(body['max_tokens'], 700)
                        self.assertEqual(body['service_tier'], 'standard_only')
                        self.assertEqual(body['inference_geo'], 'global')

    def test_uncertain_charges_keep_full_hold(self):
        for name in MODELS:
            for mode in ('missing', 'anomaly', 'interrupted'):
                with self.subTest(provider=name, mode=mode):
                    provider = self.adapter(name, mode)
                    if mode == 'interrupted' and name != 'xai':
                        with self.assertRaises((ProviderOutputError, RuntimeError)):
                            self.generate(provider, name, 'stream')
                    else:
                        self.generate(provider, name, 'stream' if mode == 'interrupted' else 'structured')
                    provider.usage_callback.assert_not_called()
                    self.assertEqual(len(self.calls), 1)

    def test_billable_length_stop_with_partial_json_uses_final_counts(self):
        for name in MODELS:
            for method in ('structured', 'stream'):
                with self.subTest(provider=name, method=method):
                    provider = self.adapter(name, 'length')
                    with self.assertRaisesRegex(ProviderOutputError, 'length'):
                        self.generate(provider, name, method)
                    provider.usage_callback.assert_called_once_with(input_tokens=100, output_tokens=15, cached_tokens=20)
                    self.assertEqual(len(self.calls), 1)

    def test_no_sdk_retries(self):
        for name in MODELS:
            with self.subTest(provider=name):
                provider = self.adapter(name, 'error')
                with self.assertRaisesRegex(Exception, 'offline'):
                    self.generate(provider, name, 'structured')
                self.assertEqual(len(self.calls), 1)
                provider.usage_callback.assert_not_called()

    def test_google_no_automatic_continuations(self):
        provider = self.adapter('google', 'continuation')
        self.generate(provider, 'google', 'structured')
        provider.usage_callback.assert_not_called()
        self.assertEqual(len(self.calls), 1)

    def test_request_cap_never_hides_excess_in_actual_usage(self):
        provider = self.adapter('google', 'excess')
        provider.output_limit = 8192
        self.generate(provider, 'google', 'structured')
        self.assertEqual(self.calls[-1]['generationConfig']['maxOutputTokens'], 4096)
        provider.usage_callback.assert_called_once_with(input_tokens=100, output_tokens=4101, cached_tokens=20)
        provider.usage_callback = None
        self.generate(provider, 'google', 'structured')
        self.assertEqual(self.calls[-1]['generationConfig']['maxOutputTokens'], 8192)
        self.assertNotIn('cacheControl', self.calls[-1])

    def test_uncapped_grok_reasoning_requires_personal_key(self):
        provider = self.adapter('xai')
        with self.assertRaisesRegex(ValueError, 'cap sponsored reasoning'):
            provider.generate('grok-4.7', 'instructions', 'tea', schema=WireReply)
        self.assertEqual(self.calls, [])
        provider.usage_callback = None
        provider.generate('grok-4.7', 'instructions', 'tea', schema=WireReply, effort='high')
        self.assertEqual(self.calls[-1]['reasoning_effort'], 'high')
