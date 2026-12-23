"""Offline SDK contract checks. Each client uses httpx.MockTransport exclusively."""
import json
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from pydantic import ValidationError
from app.core import credentials
from app.core.reply_preview import current_preview
from app.core.assistant_workspace import WireReply, TitledWireReplyWithIdeas
from app.core.cookbook_manager import RecipeDraft
from app.core.model_manager import (
    OpenAIProvider, GeminiProvider, AnthropicProvider, ModelManager, ProviderOutputError, endpoint_allowed,
    response_status,
)
from app.core.schemas import FlexiblePlan

KEY = 'test-credential-never-used-on-network'
WIRE = {'reply':'Tea for one.', 'actions':[{'tool':'add_meal','summary':'Tea',
        'payload':json.dumps({'date':'2026-12-15','meal_data':{'name':'Tea','time':'14:10'}})}],
        'buttons':[{'action':'follow_up','label':'Another tea','value':'Suggest another tea for one.'}]}
DISH = {'name':'Tea','category':'Drink','instructions':['Steep.'],'ingredients':['1 cup water'],'id':'draft'}
PLAN = {'summary_message':'Tea break','meals':[{'date':'2026-12-15','meal_type':'item_1','recipe':DISH}]}


def stream_events(provider, data, text):
    """Replay provider-native SSE through each installed SDK's parser."""
    parts = [text[:15], text[15:]]
    if provider == 'google':
        yield {'candidates': [{'index': 0, 'content': {'role': 'model', 'parts': [
            {'text': 'private reasoning', 'thought': True}, {'text': parts[0]}]}}]}
        yield {'candidates': [{'index': 0, 'content': {'role': 'model', 'parts': [{'text': parts[1]}]}}]}
        yield {'candidates': [{'index': 0, 'finishReason': 'STOP'}]}
    elif provider == 'openai':
        item = data['output'][0]
        position = {'item_id': item['id'], 'output_index': 0, 'content_index': 0}
        yield {'type': 'response.created', 'response': {**data, 'status': 'in_progress', 'output': []}}
        yield {'type': 'response.output_item.added', 'output_index': 0,
               'item': {**item, 'status': 'in_progress', 'content': []}}
        yield {'type': 'response.content_part.added', **position, 'part': {**item['content'][0], 'text': ''}}
        for part in parts:
            yield {'type': 'response.output_text.delta', **position, 'delta': part, 'logprobs': []}
        yield {'type': 'response.completed', 'response': data}
    elif provider == 'anthropic':
        yield {'type': 'message_start', 'message': {**data, 'content': [], 'stop_reason': None}}
        yield {'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}}
        for part in parts:
            yield {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': part}}
        yield {'type': 'content_block_stop', 'index': 0}
        yield {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn', 'stop_sequence': None},
               'usage': {'output_tokens': 15}}
        yield {'type': 'message_stop'}
    else:
        for part in parts:
            yield {**data, 'object': 'chat.completion.chunk', 'choices': [{'index': 0,
                   'delta': {'role': 'assistant', 'content': part}, 'finish_reason': None}]}
        yield {**data, 'object': 'chat.completion.chunk',
               'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]}


class SDKTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]

    def http(self,provider):
        if provider=="anthropic":
            import httpx2 as transport
        else:
            transport=httpx
        def send(request):
            self.assertEqual(request.method,'POST')
            self.assertEqual(request.url.scheme,'https')
            body=json.loads(request.content)
            self.assertNotIn(KEY,str(body))
            self.calls.append(body)
            parsed=json.dumps(self.output)
            if provider=='google':
                data={'candidates':[{'content':{'parts':[{'text':parsed}],'role':'model'},'finishReason':'STOP'}]}
            elif provider=='openai':
                data={'id':'resp_test','created_at':1763000000,'object':'response','model':'test',
                      'output':[{'type':'message','id':'msg_test','role':'assistant','status':'completed',
                                 'content':[{'type':'output_text','text':parsed,'annotations':[]}]}],
                      'status':'completed','parallel_tool_calls':False,'tool_choice':'auto','tools':[]}
            elif provider=='anthropic':
                data={'id':'msg_test','type':'message','role':'assistant','model':'claude-haiku-5-5',
                      'content':[{'type':'text','text':parsed}],'stop_reason':'end_turn','stop_sequence':None,
                      'usage':{'input_tokens':30,'output_tokens':15}}
            else:
                data={'id':'cmpl_test','created':1763000000,'object':'chat.completion','model':'test',
                      'choices':[{'message':{'role':'assistant','content':parsed},'index':0,'finish_reason':'stop'}]}
            if body.get('stream') or ':streamGenerateContent' in request.url.path:
                events = list(stream_events(provider, data, parsed))
                if getattr(self, 'truncate', False):
                    events.pop()
                if getattr(self, 'limited', False):
                    if provider == 'google':
                        events[-1]['candidates'][0]['finishReason'] = 'MAX_TOKENS'
                    elif provider == 'openai':
                        events[-1]['type'] = 'response.incomplete'
                        events[-1]['response'].update(status='incomplete',
                                                     incomplete_details={'reason': 'max_output_tokens'})
                    elif provider == 'anthropic':
                        events[-2]['delta']['stop_reason'] = 'max_tokens'
                    else:
                        events[-1]['choices'][0]['finish_reason'] = 'length'
                wire = ''
                for index, event in enumerate(events):
                    if provider == 'anthropic':
                        wire += 'event: ' + event['type'] + '\n'
                    if provider == 'openai':
                        event['sequence_number'] = index
                    wire += 'data: ' + json.dumps(event) + '\n\n'
                return transport.Response(200, content=wire.encode(), request=request,
                                          headers={'content-type': 'text/event-stream'})
            return transport.Response(200,json=data,request=request)
        client=transport.Client(transport=transport.MockTransport(send),timeout=3,trust_env=False)
        self.addCleanup(client.close)
        return client

    def check_adapter(self, adapter, model):
        self.output=WIRE
        reply=adapter.generate(model,'Kitchen instructions','A drink please',schema=WireReply)
        self.assertEqual(reply,WIRE)
        self.output=PLAN
        plan=adapter.generate(model,'Make a plan','Tea break',schema=FlexiblePlan)
        self.assertEqual(plan['meals'][0]['recipe']['name'],'Tea')
        self.output=DISH
        recipe=adapter.photo(model,'Read the recipe',b'dummy-jpeg',RecipeDraft)
        self.assertEqual(recipe['ingredients'],['1 cup water'])
        self.assertEqual(len(self.calls),3)

    def test_google_structured_chat_plan_and_photo(self):
        from google import genai
        provider=GeminiProvider(KEY)
        provider.client=genai.Client(api_key=KEY,vertexai=False,http_options={'httpx_client':self.http('google')})
        self.addCleanup(provider.client.close)
        self.check_adapter(provider,'gemini-3.5-flash-lite')
        self.assertIn('generationConfig',self.calls[0])
        self.assertIn('inlineData',self.calls[-1]['contents'][0]['parts'][0])
        recipe=provider.document('gemini-3.5-flash-lite','Read the recipe',b'%PDF-dummy',RecipeDraft)
        self.assertEqual(recipe['ingredients'],['1 cup water'])
        blob=self.calls[-1]['contents'][0]['parts'][0]['inlineData']
        self.assertEqual(blob.get('mimeType', blob.get('mime_type')),'application/pdf')

    def test_hydrogen_uses_low_thinking_for_ping_chat_and_plain_text(self):
        from google import genai
        provider = GeminiProvider(KEY)
        provider.client = genai.Client(api_key=KEY, vertexai=False, http_options={'httpx_client': self.http('google')})
        self.addCleanup(provider.client.close)
        model = 'gemini-4-hydrogen'
        self.output = 'OK'
        provider.ping(model)
        self.output = WIRE
        self.assertEqual(provider.generate(model, 'Kitchen instructions', 'A drink please', schema=WireReply), WIRE)
        self.output = 'Tea'
        self.assertEqual(provider.simple_generate(model, 'Be concise', 'Suggest a drink'), '"Tea"')
        self.assertEqual(len(self.calls), 3)
        for payload in self.calls:
            thinking = payload['generationConfig']['thinkingConfig']
            self.assertEqual(thinking, {'thinkingLevel': 'LOW'})
        generated = self.calls[1]['generationConfig']
        self.assertNotIn('responseSchema', generated)
        self.assertEqual(generated['responseMimeType'], 'application/json')
        wire_schema = generated['responseJsonSchema']
        self.assertEqual(wire_schema['$defs']['WireOperation']['properties']['tool']['type'], 'string')
        self.assertNotIn('maxItems', wire_schema['properties']['actions'])
        self.assertEqual(WireReply.model_json_schema()['properties']['actions']['maxItems'], 200)
        self.output = {'reply':'Too many changes', 'actions':WIRE['actions'] * 201}
        with self.assertRaises(ValidationError):
            provider.generate(model, 'Kitchen instructions', 'A drink please', schema=WireReply)

    def test_google_ping_requires_visible_text_and_maps_output_limit(self):
        from google import genai
        for reason in ('STOP', 'MAX_TOKENS'):
            with self.subTest(reason=reason):
                def send(request):
                    return httpx.Response(200, json={'candidates': [{
                        'content': {'role': 'model', 'parts': [{'text': 'internal thought', 'thought': True}]},
                        'finishReason': reason,
                    }]}, request=request)

                provider = GeminiProvider(KEY)
                transport = httpx.Client(transport=httpx.MockTransport(send), timeout=3, trust_env=False)
                with transport:
                    provider.client = genai.Client(api_key=KEY, vertexai=False, http_options={'httpx_client': transport})
                    self.addCleanup(provider.client.close)
                    with self.assertRaises(ProviderOutputError) as failure:
                        provider.ping('gemini-4-hydrogen')
                expected = 'empty reply' if reason == 'STOP' else 'reply limit'
                self.assertIn(expected, response_status(failure.exception)[1])

    def test_openai_structured_chat_plan_and_photo(self):
        from openai import OpenAI
        provider=OpenAIProvider(KEY)
        provider.client=OpenAI(api_key=KEY,http_client=self.http('openai'),max_retries=0)
        self.check_adapter(provider,'gpt-6-luna')
        for req in self.calls:
            self.assertFalse(req['store'])
            self.assertEqual(req['text']['format']['type'],'json_schema')
        self.assertEqual(self.calls[-1]['input'][0]['content'][0]['type'],'input_image')

    def test_discovery_reads_only_official_metadata_with_sdk_pagination(self):
        from google import genai
        from anthropic import Anthropic
        from openai import OpenAI
        import httpx2
        from app.core.model_catalog import fetch_models

        requests = []

        def send(request):
            self.assertEqual(request.method,'GET')
            self.assertNotIn(KEY,str(request.url))
            self.assertFalse(request.content)
            host = request.url.host
            requests.append((host,request.url.path))
            if host == 'generativelanguage.googleapis.com':
                if request.url.params.get('pageToken') == 'next':
                    data = {'models':[{'name':'models/gemini-a','supportedGenerationMethods':['generateContent']},
                                      {'name':'models/gemini-helium','displayName':'Gemini Helium',
                                       'supportedGenerationMethods':['generateContent']}]}
                else:
                    data = {'models':[{'name':'models/gemini-b','supportedGenerationMethods':['embedContent']}],
                            'nextPageToken':'next'}
            elif host == 'api.anthropic.com':
                data = {'data':[{'id':'claude-a','display_name':'Claude A','lifecycle':'active',
                                 'type':'model','created_at':'2026-01-12T10:00:00Z'}], 'has_more':False}
                return httpx2.Response(200,json=data,request=request)
            else:
                name = 'gpt-a' if host == 'api.openai.com' else 'grok-a'
                data = {'object':'list','data':[{'id':name,'object':'model','created':1,'owned_by':'test'}]}
            return httpx.Response(200,json=data,request=request)

        google = GeminiProvider(KEY)
        anthropic = AnthropicProvider(KEY)
        with httpx.Client(transport=httpx.MockTransport(send)) as client, \
                httpx2.Client(transport=httpx2.MockTransport(send)) as second:
            google.client = genai.Client(api_key=KEY,vertexai=False,http_options={'httpx_client':client})
            self.addCleanup(google.client.close)
            self.assertEqual(fetch_models('google',google),{'gemini-a':'gemini-a','gemini-helium':'Gemini 4 Helium'})
            anthropic.client = Anthropic(api_key=KEY,http_client=second,max_retries=0)
            self.assertEqual(fetch_models('anthropic',anthropic),{'claude-a':'Claude A'})
            for provider,host,mid in [('openai','https://api.openai.com/v1','gpt-a'),('xai','https://api.x.ai/v1','grok-a')]:
                adapter = OpenAIProvider(KEY,host)
                adapter.client = OpenAI(api_key=KEY,base_url=host,http_client=client,max_retries=0)
                self.assertEqual(fetch_models(provider,adapter),{mid:mid})
        self.assertEqual(requests,[('generativelanguage.googleapis.com','/v1beta/models')]*2 + [
            ('api.anthropic.com','/v1/models'),('api.openai.com','/v1/models'),('api.x.ai','/v1/models')])

    def test_anthropic_structured_chat_plan_and_photo(self):
        from anthropic import Anthropic
        provider=AnthropicProvider(KEY)
        provider.client=Anthropic(api_key=KEY,http_client=self.http('anthropic'),max_retries=0)
        self.check_adapter(provider,'claude-haiku-5-5')
        self.assertEqual(self.calls[-1]['messages'][0]['content'][0]['type'],'image')
        self.assertIn('output_config',self.calls[0])

    def test_openai_compatible_chat_plan_and_photo(self):
        from openai import OpenAI
        provider=OpenAIProvider(KEY,'https://models.example.test/v1')
        provider.client=OpenAI(api_key=KEY,base_url=provider.base_url,http_client=self.http('compatible'),max_retries=0)
        self.check_adapter(provider,'compatible')
        self.assertEqual(self.calls[0]['response_format']['type'],'json_schema')

    def test_native_openai_and_grok_control_quick_test_reasoning(self):
        from openai import OpenAI
        self.output = 'OK'
        official = OpenAIProvider(KEY)
        official.client = OpenAI(api_key=KEY, http_client=self.http('openai'), max_retries=0)
        official.ping('gpt-6-luna')
        self.assertEqual(self.calls[-1]['reasoning'], {'effort': 'none'})
        self.assertFalse(self.calls[-1]['store'])

        grok = OpenAIProvider(KEY, 'https://api.x.ai/v1')
        grok.client = OpenAI(api_key=KEY, base_url=grok.base_url, http_client=self.http('compatible'), max_retries=0)
        grok.ping('grok-4.7')
        self.output = WIRE
        self.assertEqual(grok.generate('grok-4.7', 'Kitchen instructions', 'A drink', schema=WireReply), WIRE)
        for payload in self.calls[-2:]:
            self.assertIn('max_completion_tokens', payload)
            self.assertNotIn('max_tokens', payload)
            self.assertEqual(payload['reasoning_effort'], 'low')

    def adapters(self):
        from anthropic import Anthropic
        from google import genai
        from openai import OpenAI

        google = GeminiProvider(KEY)
        google.client = genai.Client(api_key=KEY, vertexai=False, http_options={'httpx_client': self.http('google')})
        self.addCleanup(google.client.close)
        openai = OpenAIProvider(KEY)
        openai.client = OpenAI(api_key=KEY, http_client=self.http('openai'), max_retries=0)
        claude = AnthropicProvider(KEY)
        claude.client = Anthropic(api_key=KEY, http_client=self.http('anthropic'), max_retries=0)
        grok = OpenAIProvider(KEY, 'https://api.x.ai/v1')
        grok.client = OpenAI(api_key=KEY, base_url=grok.base_url, http_client=self.http('compatible'), max_retries=0)
        return [(google, 'gemini-4-neon'), (openai, 'gpt-6.2-sol'),
                (claude, 'claude-sonnet-5-5'), (grok, 'grok-4.7')]

    def test_preview_streams_one_validated_reply_per_provider(self):
        self.output = {**WIRE, 'chat_title': 'Winter tea blends', 'next_chat_ideas': ['Make iced tea']}
        for adapter, model in self.adapters():
            with self.subTest(model=model):
                deltas = []
                token = current_preview.set(deltas.append)
                try:
                    reply = adapter.generate(model, 'Suggest a drink', 'Something warm',
                                             schema=TitledWireReplyWithIdeas, effort='medium')
                finally:
                    current_preview.reset(token)
                self.assertEqual(reply, self.output)
                self.assertEqual(len(deltas), 2)
                self.assertEqual(''.join(deltas), json.dumps(self.output))
        self.assertEqual(len(self.calls), 4)

    def test_truncated_stream_never_commits_or_retries(self):
        self.output = WIRE
        self.truncate = True
        for adapter, model in self.adapters():
            with self.subTest(model=model):
                token = current_preview.set(lambda delta: None)
                try:
                    with self.assertRaises((ProviderOutputError, RuntimeError)):
                        adapter.generate(model, 'Suggest a drink', 'Something warm', schema=WireReply)
                finally:
                    current_preview.reset(token)
        self.assertEqual(len(self.calls), 4)

    def test_preview_honors_provider_token_limits_even_with_complete_json(self):
        from openai import LengthFinishReasonError
        self.output = WIRE
        self.limited = True
        for adapter, model in self.adapters():
            with self.subTest(model=model):
                token = current_preview.set(lambda delta: None)
                try:
                    with self.assertRaises((ProviderOutputError, LengthFinishReasonError)) as caught:
                        adapter.generate(model, 'Suggest a drink', 'Something warm', schema=WireReply)
                finally:
                    current_preview.reset(token)
                self.assertIn('reply limit', response_status(caught.exception)[1])
        self.assertEqual(len(self.calls), 4)

    def test_custom_connection_always_uses_nonstreaming_parse(self):
        from openai import OpenAI
        self.output = WIRE
        for url in ('https://models.example.test/v1', 'https://api.x.ai/v1', None):
            adapter = OpenAIProvider(KEY, url, custom=True)
            adapter.client = OpenAI(api_key=KEY, base_url=url,
                                    http_client=self.http('compatible' if url else 'openai'), max_retries=0)
            token = current_preview.set(self.fail)
            try:
                self.assertEqual(adapter.generate('test', 'Tea', 'Tea', schema=WireReply), WIRE)
            finally:
                current_preview.reset(token)
            self.assertFalse(self.calls[-1].get('stream'))

    def test_agent_effort_is_serialized_by_each_provider(self):
        adapters = self.adapters()

        self.output = {**WIRE, 'chat_title': 'Winter tea blends', 'next_chat_ideas': ['Make iced tea']}
        for effort in ('low', 'medium', 'high'):
            self.calls.clear()
            for adapter, model in adapters:
                self.assertEqual(adapter.generate(model, 'Suggest a drink', 'Something warm',
                                                  schema=TitledWireReplyWithIdeas, effort=effort), self.output)
            self.assertEqual(self.calls[0]['generationConfig']['thinkingConfig'], {'thinkingLevel': effort.upper()})
            self.assertEqual(self.calls[1]['reasoning'], {'effort': effort})
            self.assertEqual(self.calls[2]['output_config']['effort'], effort)
            self.assertEqual(self.calls[2]['thinking'], {'type': 'adaptive'})
            self.assertEqual(self.calls[3]['reasoning_effort'], effort)


class ProviderPolicyTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.temp=Path(temp.name)
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.dict(os.environ,{'ARBY_ALLOW_ENV_KEYS':'false','ARBY_MODEL_HOSTS':'models.example.test',
                                               'ARBY_CREDENTIAL_SECRET':'test-only-credential-root','ARBY_PREVIEW_CHANNEL':''}))
        self.enterContext(patch.object(credentials,'_master',None))
        credentials.configure('test-only-sessions')
        self.manager=ModelManager(base_dir=str(self.temp),user_id='alice',user_keys={'openai':KEY})

    def test_encryption_domain_and_account_scoping(self):
        sealed=credentials.seal(KEY,'alice','openai')
        self.assertNotIn(KEY,sealed)
        self.assertNotEqual(sealed,credentials.seal(KEY,'alice','openai'))
        self.assertEqual(credentials.unlock(sealed,'alice','openai'),KEY)
        for identity,purpose in [('bob','openai'),('alice','anthropic'),('alice','mail')]:
            self.assertIsNone(credentials.unlock(sealed,identity,purpose))
        with patch.dict(os.environ,{'ARBY_PREVIEW_CHANNEL':'rb2'}):
            self.assertIsNone(credentials.unlock(sealed,'alice','openai'))
        self.assertIsNone(credentials.unlock(KEY,'alice','openai'))

    def test_automatic_builtin_and_explicit(self):
        self.assertEqual(self.manager.choose(),'gpt-6-luna')
        self.manager.save_config({'core_model':'builtin'})
        self.assertEqual(self.manager.choose(),'builtin')
        self.assertEqual(self.manager.choose('gpt-6-luna'),'gpt-6-luna')
        with self.assertRaises(ValueError): self.manager.choose('missing')
        with patch.dict(os.environ,{'ARBY_ALLOW_ENV_KEYS':'true','OPENAI_API_KEY':KEY}):
            guest=ModelManager(base_dir=str(self.temp), user_id='trial-fixture',user_keys={'openai':KEY})
            self.assertFalse(guest.providers)

    def test_discovery_is_not_a_paid_generation(self):
        p=self.manager.providers['openai']
        with patch.object(p,'ping') as ping:
            p.client=SimpleNamespace(models=SimpleNamespace(list=lambda **options:[SimpleNamespace(id='gpt-new')]))
            result=self.manager.discover_and_refresh_models()
        ping.assert_not_called()
        self.assertEqual(result['discovered'],1)
        self.assertEqual(result['tested'],0)
        self.assertEqual(self.manager.choose('gpt-new'),'gpt-new')

    def test_missing_pinned_model_never_redirects_requests(self):
        manager = ModelManager(base_dir=str(self.temp), user_id='alice', user_keys={'google':KEY,'openai':KEY})
        manager.set_core_model('gemini-4-hydrogen')
        with patch('app.core.model_catalog.fetch_models', side_effect=lambda name, provider:
                   {'gemini-helium':'Gemini Helium'} if name == 'google' else {'gpt-6-luna':'GPT-6 Luna'}):
            manager.discover_and_refresh_models(automatic=True)
        self.assertEqual(manager.choose(), 'builtin')
        self.assertEqual(next(m['name'] for m in manager.get_available_models() if m['id'] == 'gemini-helium'),
                         'Gemini 4 Helium')
        self.assertEqual(manager.load_config()['core_model'], 'gemini-4-hydrogen')
        self.assertEqual(manager.choose('gpt-6-luna'), 'gpt-6-luna')

    def test_refresh_per_provider_filters_and_keeps_pins_custom_rates_and_hidden_models(self):
        keys = dict.fromkeys(('google','openai','anthropic','xai'), KEY)
        manager = ModelManager(base_dir=str(self.temp), user_id='alice', user_keys=keys)
        self.assertEqual(manager.choose(), 'gemini-4-hydrogen')
        manager.set_core_model('gemini-4-hydrogen')
        manager.add_custom_model('gpt-from-user','Kitchen favorite','openai')
        manager.hide_model('gemini-4-carbon')
        manager.update_model_cost('gemini-4-hydrogen', 1, 3)
        rows = {
            'google': [
                SimpleNamespace(name='models/gemini-4-hydrogen', supported_actions=['generateContent']),
                SimpleNamespace(name='models/gemini-beta', display_name='Gemini beta'),
                SimpleNamespace(name='models/gemini-nochat', supported_actions=['embedContent']),
                SimpleNamespace(name='models/gemini-4-carbon'),
                SimpleNamespace(name='models/gemini-4-argon'),
                SimpleNamespace(name='models/gemini-live-test'),
            ],
            'openai': [
                SimpleNamespace(id='gpt-next'), SimpleNamespace(id='gpt-older',shutdown_date='2020-01-01'),
                SimpleNamespace(id='gpt-audio-test'), SimpleNamespace(id='gpt-image-3'),
                SimpleNamespace(id='gemini-foreign'), SimpleNamespace(id='gpt-../unwanted'),
            ],
            'anthropic': [
                SimpleNamespace(id='claude-next',lifecycle='active'),
                SimpleNamespace(id='claude-older',lifecycle='deprecated'),
                SimpleNamespace(id='claude-unsupported',capabilities=SimpleNamespace(
                    structured_outputs=SimpleNamespace(supported=False))),
            ],
            'xai': [SimpleNamespace(id='grok-next'), SimpleNamespace(id='grok-imagine-test')],
        }
        for name, provider in manager.providers.items():
            provider.client = SimpleNamespace(models=SimpleNamespace(list=lambda name=name, **opts:rows[name]))
        self.assertTrue(manager.catalog_due())
        result = manager.discover_and_refresh_models(automatic=True)
        self.assertFalse(manager.catalog_due())
        self.assertEqual(result['discovered'],4)
        self.assertEqual(manager.choose(),'gemini-4-hydrogen')
        models = {m['id']:m for m in manager.get_available_models() if not m['locked']}
        self.assertEqual(set(models), {'gemini-4-hydrogen','gemini-beta','gpt-from-user','gpt-next','claude-next','grok-next'})
        self.assertEqual(models['gemini-beta']['name'],'Gemini beta')
        self.assertEqual(models['gemini-4-hydrogen']['cost_out'],3)
        self.assertEqual(models['gpt-from-user']['name'],'Kitchen favorite')
        self.assertEqual(len(manager.load_config()['custom_models']),1)
        self.assertNotIn(KEY,Path(manager.catalog_path).read_text())
        manager.hide_model('gpt-next')
        self.assertNotIn('gpt-next',[m['id'] for m in manager.get_available_models()])

    def test_automatic_refresh_reuses_success_and_survives_outage_and_rotation(self):
        from app.core import model_catalog
        connected = self.manager
        with patch.object(model_catalog, 'fetch_models', return_value={'gpt-test':'Test'}) as read:
            with patch.object(model_catalog.time,'time',return_value=100_000):
                connected.discover_and_refresh_models(automatic=True)
                connected.discover_and_refresh_models(automatic=True)
                read.assert_called_once()
                self.assertEqual(connected.choose(),'gpt-test')
            with patch.object(model_catalog.time,'time',return_value=200_000):
                self.assertTrue(connected.catalog_due())
                read.side_effect = TimeoutError(KEY)
                result = connected.discover_and_refresh_models(automatic=True)
                self.assertNotIn(KEY,json.dumps(result))
                self.assertEqual(result['results'][0]['status'],'error')
                self.assertFalse(connected.catalog_due())
                self.assertEqual(connected.choose(),'gpt-test')
            with patch.object(model_catalog.time,'time',return_value=201_000):
                self.assertTrue(connected.catalog_due())
                def rotate(*args):
                    connected.forget_catalog({'openai'})
                    return {'gpt-stale':'Old account'}
                read.side_effect = rotate
                connected.discover_and_refresh_models(automatic=True)
                self.assertNotIn('gpt-stale',[m['id'] for m in connected.get_available_models()])
                self.assertTrue(connected.catalog_due())

    def test_dedicated_custom_key_is_encrypted_never_displayed(self):
        origin='https://models.example.test/v1'
        self.assertTrue(endpoint_allowed(origin))
        self.assertFalse(endpoint_allowed('http://models.example.test'))
        self.assertFalse(endpoint_allowed('https://unapproved.example.test'))
        self.assertFalse(endpoint_allowed('https://name:secret@models.example.test'))
        with self.assertRaises(ValueError): self.manager.add_custom_model('custom-1','Mine','custom',origin)
        self.manager.add_custom_model('custom-1','Mine','custom',origin,KEY)
        self.assertNotIn(KEY,json.dumps(self.manager.load_config()))
        self.assertNotIn('api_key',json.dumps(self.manager.get_available_models()))
        self.assertEqual(self.manager._get_provider_for_model('custom-1').key,KEY)
        self.manager.hide_model('custom-1')
        with self.assertRaises(ValueError):self.manager._get_provider_for_model('custom-1')

    def test_diagnostics_omit_provider_secrets(self):
        error=RuntimeError(KEY)
        error.status_code=401
        self.assertNotIn(KEY,response_status(error)[1])
        with patch.object(self.manager.providers['openai'],'generate',side_effect=error):
            with self.assertRaises(ValueError) as ex:
                self.manager.generate('gpt-6-luna','instruction','tea',schema=WireReply)
        self.assertNotIn(KEY,str(ex.exception))
