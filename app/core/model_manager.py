"""Provider adapters and account-scoped model preferences for Arby.

Model discovery reads provider catalogs. Only an explicit test or kitchen
request submits a prompt. API clients are lazy, so opening a saved recipe
or signing in doesn't create network clients.
"""
import base64
import hashlib
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import cached_property
from urllib.parse import urlsplit

from pydantic import ValidationError

from app.core.credentials import seal, unlock
from app.core.reply_preview import current_preview
from app.core.schemas import WeeklyPlan
from app.core import document_store, model_catalog
from app.core.allowance import Allowance, INCLUDED_ID, PersonalLimits, is_included
from app.core.storage import file_lock, read_json, write_json

MAX_INPUT_BYTES = 96_000
MAX_PHOTO_BYTES = 6_000_000
MAX_PDF_BYTES = 10_000_000
MAX_OUTPUT_TOKENS = 8192
MAX_PLAIN_TOKENS = 4096


class ProviderOutputError(ValueError):
    """A provider reply could not be used. The reason comes from our adapters."""

    def __init__(self, reason='empty'):
        super().__init__(reason)
        self.reason = reason


def _require_reply_text(text):
    if not isinstance(text, str) or not text.strip():
        raise ProviderOutputError()


def _bounded_text(instructions, prompt=''):
    if (not isinstance(instructions, str) or not isinstance(prompt, str)
            or len(instructions.encode('utf-8')) + len(prompt.encode('utf-8')) > MAX_INPUT_BYTES):
        raise ValueError('This request is too large. Split it or turn off extra kitchen sources.')


def _bounded_photo(image):
    if not isinstance(image, bytes) or not 0 < len(image) <= MAX_PHOTO_BYTES:
        raise ValueError('Use a photo up to 6 MB or the on-device text reader.')


def recipient_id(provider, model_id, endpoint=''):
    # Distinguish destinations even when a user reuses a model ID. No secrets.
    return hashlib.sha256(json.dumps([provider, model_id, endpoint or '']).encode()).hexdigest()


NEON_MODEL = 'gemini-4-neon'
CHAT_EFFORTS = ('low', 'medium', 'high')
EFFORT_MODELS = {
    'google': {'gemini-4-hydrogen', model_catalog.HELIUM_ID, NEON_MODEL, 'gemini-4-carbon'},
    'openai': {'gpt-6-luna', 'gpt-6.1-terra', 'gpt-6.2-sol', 'gpt-6.3-astra'},
    'anthropic': {'claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-2'},
    'xai': {'grok-4.7', 'grok-4.6', 'grok-4.5'},
}


def catalog():
    # Estimated standard USD rates per million tokens, editable in Settings.
    # Estimates are informational. A connected provider controls actual billing.
    promo = date.today() < date(2027, 1, 1)
    return [
        ('gemini-4-hydrogen', 'Gemini 4 Hydrogen', 'google', 1.50, 7.50, True),
        (model_catalog.HELIUM_ID, model_catalog.HELIUM_LABEL, 'google', 1.50, 7.50, False),
        ('gemini-4-neon', 'Gemini 4 Neon', 'google', 3.00, 15.00, False),
        ('gemini-4-carbon', 'Gemini 4 Carbon', 'google', 4.00, 20.00, False),
        ('gemini-3.5-flash-lite', 'Gemini 3.5 Flash-Lite', 'google', 0.30, 2.50, False),
        ('gemini-3.8-flash', 'Gemini 3.8 Flash', 'google', .75 if promo else 1.50, 3.75 if promo else 7.50, False),
        ('gpt-6-luna', 'GPT-6 Luna', 'openai', .10, .50, True),
        ('gpt-6.1-terra', 'GPT-6.1 Terra', 'openai', 1.00, 5.00, False),
        ('gpt-6.2-sol', 'GPT-6.2 Sol', 'openai', 2.00, 10.00, False),
        ('gpt-6.3-astra', 'GPT-6.3 Astra', 'openai', 8.00, 40.00, False),
        ('claude-haiku-5-5', 'Claude Haiku 5.5', 'anthropic', .10, .50, True),
        ('claude-sonnet-5-5', 'Claude Sonnet 5.5', 'anthropic', 2.00, 10.00, False),
        ('claude-opus-5-5', 'Claude Opus 5.5', 'anthropic', 4.00, 20.00, False),
        ('claude-fable-5-2', 'Claude Fable 5.2', 'anthropic', 8.00, 40.00, False),
        ('grok-4.7', 'Grok 4.7', 'xai', 2.00, 6.00, False),
    ]


def _token_counts(*values):
    return all(type(value) is int and value >= 0 for value in values)


def _optional_count(value):
    return 0 if value is None else value


class _MeteredProvider:
    """Only sponsored clients have a callback. Missing usage leaves the hold intact."""

    usage_callback = None
    output_limit = MAX_OUTPUT_TOKENS

    def _limit(self, maximum=MAX_OUTPUT_TOKENS):
        if self.usage_callback is None:
            return min(self.output_limit, maximum)
        return min(self.output_limit, maximum, MAX_PLAIN_TOKENS)

    def _record(self, inputs, outputs, cached, total):
        if (_token_counts(inputs, outputs, cached, total) and inputs > 0 and outputs > 0
                and cached <= inputs and inputs + outputs == total):
            self.usage_callback(input_tokens=inputs, output_tokens=outputs, cached_tokens=cached)


class GeminiProvider(_MeteredProvider):
    def __init__(self, api_key):
        self.key = api_key

    @cached_property
    def client(self):
        import httpx
        from google import genai
        return genai.Client(api_key=self.key, vertexai=False, http_options={
            'base_url': 'https://generativelanguage.googleapis.com',
            'timeout': 90000, 'retry_options': {'attempts': 1},
            'httpx_client': httpx.Client(follow_redirects=False, timeout=90, trust_env=False),
        })

    def _thinking(self, model_id, effort=None):
        # Each SDK continuation would be another request against one reservation.
        options, body = {}, {}
        if self.usage_callback is not None:
            options['automatic_continuation'] = False
            # Prevent Gemini 4 paid cache writes while allowing discounted reads.
            body['cacheControl'] = {'mode': 'OFF'}
        if model_id in EFFORT_MODELS['google']:
            # Its high default can spend an interactive request's entire
            # token cap on thinking before the first visible reply.
            # The pinned SDK serializes the nested option as thinking_level.
            # Use Google's documented REST field name on the wire.
            body['generationConfig'] = {'thinkingConfig': {'thinkingLevel': (effort or 'low').upper()}}
        if body:
            options['http_options'] = {'extra_body': body}
        return options

    def _usage(self, result):
        if self.usage_callback is None:
            return
        usage = getattr(result, 'usage_metadata', None)
        if not usage or usage.tool_use_prompt_token_count:
            return
        visible = _optional_count(usage.candidates_token_count)
        thoughts = _optional_count(usage.thoughts_token_count)
        if _token_counts(visible, thoughts):
            self._record(usage.prompt_token_count, visible + thoughts,
                         _optional_count(usage.cached_content_token_count), usage.total_token_count)

    def _check_finish(self, result, *, streaming=False):
        for candidate in result.candidates or []:
            reason = candidate.finish_reason
            if reason == 'MAX_TOKENS':
                self._usage(result)
                raise ProviderOutputError('length')
            if reason in ('SAFETY', 'BLOCKLIST', 'PROHIBITED_CONTENT', 'RECITATION'):
                raise ProviderOutputError('blocked')
        if getattr(result.prompt_feedback, 'block_reason', None) not in (None, 'BLOCKED_REASON_UNSPECIFIED'):
            raise ProviderOutputError('blocked')
        if not streaming and result.candidates and result.candidates[0].finish_reason == 'STOP':
            self._usage(result)

    def ping(self, model_id):
        thinking = self._thinking(model_id)
        result = self.client.models.generate_content(model=model_id, contents='Reply OK.',
            config={'max_output_tokens': self._limit(256 if model_id in EFFORT_MODELS['google'] else 16), **thinking})
        self._check_finish(result)
        _require_reply_text(result.text)

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan, *, effort=None):
        from google import genai
        parts = [genai.types.Part.from_uri(file_uri=f.uri, mime_type=f.mime_type) for f in files or []]
        parts.append(user_prompt)
        return self.structured(model_id, system_instruction, parts, schema, effort=effort)

    def structured(self, model_id, instructions, parts, schema, *, effort=None):
        wire_schema = schema.model_json_schema()

        def simplify_arrays(node):
            if isinstance(node, dict):
                if node.get('type') == 'array':
                    # Gemini's grammar can duplicate each branch for every
                    # counted item. Pydantic applies the original limits below.
                    node.pop('maxItems', None)
                for child in node.values():
                    simplify_arrays(child)
            elif isinstance(node, list):
                for child in node:
                    simplify_arrays(child)

        simplify_arrays(wire_schema)
        config = {
            'system_instruction': instructions, 'response_mime_type': 'application/json',
            'response_json_schema': wire_schema, 'max_output_tokens': self._limit(),
            **self._thinking(model_id, effort)}
        preview = current_preview.get()
        if preview is not None:
            chunks = []
            finished = False
            for chunk in self.client.models.generate_content_stream(model=model_id, contents=parts, config=config):
                self._check_finish(chunk, streaming=True)
                if not chunk.candidates:
                    continue
                candidate = chunk.candidates[0]
                if candidate.finish_reason:
                    if candidate.finish_reason != 'STOP':
                        raise ProviderOutputError()
                    finished = True
                for part in getattr(candidate.content, 'parts', None) or []:
                    if part.text and not part.thought:
                        chunks.append(part.text)
                        preview(part.text)
            if not finished or not chunks:
                raise ProviderOutputError()
            # Stream metadata is cumulative. Only the terminal chunk counts.
            self._usage(chunk)
            return schema.model_validate_json(''.join(chunks)).model_dump()
        result = self.client.models.generate_content(model=model_id, contents=parts, config=config)
        self._check_finish(result)
        if result.parsed is not None:
            return schema.model_validate(result.parsed).model_dump()
        if result.text:
            return schema.model_validate_json(result.text).model_dump()
        raise ProviderOutputError()

    def photo(self, model_id, prompt, image, schema):
        from google import genai
        part = genai.types.Part.from_bytes(data=image, mime_type='image/jpeg')
        return self.structured(model_id, prompt, [part, 'Read this photo.'], schema)

    def document(self, model_id, prompt, pdf, schema):
        from google import genai
        part = genai.types.Part.from_bytes(data=pdf, mime_type='application/pdf')
        return self.structured(model_id, prompt, [part, 'Read this recipe.'], schema)

    def simple_generate(self, model_id, system_instruction, user_prompt):
        result = self.client.models.generate_content(model=model_id, contents=user_prompt,
            config={'system_instruction': system_instruction, 'max_output_tokens': self._limit(MAX_PLAIN_TOKENS),
                    **self._thinking(model_id)})
        self._check_finish(result)
        _require_reply_text(result.text)
        return result.text

    def upload_file(self, file_path, mime_type=None):
        with open(file_path, 'rb') as source:
            return self.client.files.upload(file=source, config={'mime_type': mime_type})


class OpenAIProvider(_MeteredProvider):
    def __init__(self, api_key, base_url=None, *, custom=False):
        self.key = api_key
        self.base_url = base_url
        self.custom = custom

    @cached_property
    def client(self):
        import httpx
        from openai import OpenAI
        return OpenAI(api_key=self.key, base_url=self.base_url or 'https://api.openai.com/v1',
                      timeout=90, max_retries=0,
                      http_client=httpx.Client(follow_redirects=False, timeout=90, trust_env=False))

    def _chat_options(self, model_id, tokens, effort=None):
        if self.usage_callback is not None:
            # Grok caps only visible output. 4.3 supports explicitly disabling
            # reasoning so a single request can't exceed the output reservation.
            if self.base_url != 'https://api.x.ai/v1' or model_id != 'grok-4.3':
                raise ValueError('This model cannot cap sponsored reasoning.')
            return {'max_completion_tokens': self._limit(tokens), 'reasoning_effort': 'none'}
        if self.base_url == 'https://api.x.ai/v1' and model_id in EFFORT_MODELS['xai']:
            return {'max_completion_tokens': self._limit(tokens), 'reasoning_effort': effort or 'low'}
        return {'max_tokens': self._limit(tokens)}

    def _sponsored_options(self):
        # Avoid project-level priority pricing and GPT-6 implicit cache writes.
        if self.usage_callback is None:
            return {}
        return {'service_tier': 'default', 'prompt_cache_options': {'mode': 'explicit'}}

    def _usage(self, result):
        if self.usage_callback is None or not getattr(result, 'usage', None):
            return
        usage = result.usage
        if not self.base_url and (result.status == 'completed' or
                (result.status == 'incomplete' and getattr(result.incomplete_details, 'reason', None) == 'max_output_tokens')):
            details = usage.input_tokens_details
            if getattr(details, 'cache_write_tokens', None):
                return
            # Responses output_tokens already includes reasoning.
            reasoning = _optional_count(getattr(usage.output_tokens_details, 'reasoning_tokens', None))
            if _token_counts(usage.output_tokens, reasoning) and reasoning <= usage.output_tokens:
                self._record(usage.input_tokens, usage.output_tokens,
                             _optional_count(getattr(details, 'cached_tokens', None)), usage.total_tokens)
        elif (self.base_url == 'https://api.x.ai/v1' and result.choices
              and result.choices[0].finish_reason in ('stop', 'length')):
            # Grok Chat Completions adds reasoning separately to total_tokens.
            reasoning = _optional_count(getattr(usage.completion_tokens_details, 'reasoning_tokens', None))
            cached = _optional_count(getattr(usage.prompt_tokens_details, 'cached_tokens', None))
            if _token_counts(usage.completion_tokens, reasoning):
                self._record(usage.prompt_tokens, usage.completion_tokens + reasoning, cached, usage.total_tokens)

    def _check_response_status(self, result):
        self._usage(result)
        details = getattr(result, 'incomplete_details', None)
        reason = getattr(details, 'reason', None)
        if reason == 'max_output_tokens':
            raise ProviderOutputError('length')
        if reason == 'content_filter':
            raise ProviderOutputError('blocked')

    def ping(self, model_id):
        if not self.base_url:
            reasoning = {'reasoning': {'effort': 'none'}} if model_id.startswith(('gpt-6-', 'gpt-6.')) else {}
            result = self.client.responses.create(model=model_id, input='Reply OK.',
                max_output_tokens=self._limit(32), store=False, **reasoning, **self._sponsored_options())
            self._check_response_status(result)
            _require_reply_text(result.output_text)
        else:
            options = self._chat_options(model_id, 16)
            if 'reasoning_effort' in options:
                options['max_completion_tokens'] = self._limit(256)
            result = self.client.chat.completions.create(model=model_id,
                messages=[{'role':'user', 'content':'Reply OK.'}], **options)
            if not result.choices:
                raise ProviderOutputError()
            self._usage(result)
            choice = result.choices[0]
            if choice.finish_reason == 'length':
                raise ProviderOutputError('length')
            if choice.finish_reason == 'content_filter' or choice.message.refusal:
                raise ProviderOutputError('blocked')
            _require_reply_text(choice.message.content)

    def structured(self, model_id, instructions, content, schema, *, effort=None):
        preview = None if self.custom else current_preview.get()
        sponsored = self.usage_callback is not None
        if sponsored:
            # Reuse the SDK's strict JSON schema conversion, but postpone local
            # validation until after billing. SDK auto-parsers can raise on cut-off
            # JSON before exposing the terminal usage event. No tools are sent.
            from openai import pydantic_function_tool
            strict = pydantic_function_tool(schema)['function']['parameters']
            spec = {'name': schema.__name__, 'strict': True, 'schema': strict}
        if not self.base_url:
            reasoning = {'reasoning': {'effort': effort}} if effort else {}
            params = dict(model=model_id, instructions=instructions, input=content,
                          store=False, max_output_tokens=self._limit(),
                          **reasoning, **self._sponsored_options())
            if sponsored:
                params['text'] = {'format': {'type': 'json_schema', **spec}}
            else:
                params['text_format'] = schema
            if preview is None:
                result = self.client.responses.create(**params) if sponsored else self.client.responses.parse(**params)
            else:
                with self.client.responses.stream(**params) as stream:
                    for event in stream:
                        if event.type == 'response.output_text.delta':
                            preview(event.delta)
                        elif event.type == 'response.incomplete':
                            self._check_response_status(event.response)
                            raise ProviderOutputError()
                        elif event.type == 'response.refusal.delta':
                            raise ProviderOutputError('blocked')
                        elif event.type in ('response.failed', 'error'):
                            raise ProviderOutputError()
                    result = stream.get_final_response()
                    if result.status != 'completed':
                        self._check_response_status(result)
                        raise ProviderOutputError()
            self._check_response_status(result)
            if sponsored:
                if result.status != 'completed' or not result.output_text:
                    raise ProviderOutputError()
                return schema.model_validate_json(result.output_text).model_dump()
            parsed = result.output_parsed
        else:
            params = dict(model=model_id,
                messages=[{'role':'system','content':instructions}, {'role':'user','content':content}],
                response_format={'type': 'json_schema', 'json_schema': spec} if sponsored else schema,
                **self._chat_options(model_id, MAX_OUTPUT_TOKENS, effort))
            streaming = preview is not None and self.base_url == 'https://api.x.ai/v1'
            if streaming:
                if sponsored:
                    params['stream_options'] = {'include_usage': True}
                with self.client.chat.completions.stream(**params) as stream:
                    for event in stream:
                        if event.type == 'content.delta':
                            preview(event.delta)
                    result = stream.current_completion_snapshot if sponsored else stream.get_final_completion()
            else:
                client = self.client.chat.completions
                result = client.create(**params) if sponsored else client.parse(**params)
            if sponsored:
                self._usage(result)
                if result.choices and result.choices[0].finish_reason == 'length':
                    raise ProviderOutputError('length')
                if not result.choices or result.choices[0].finish_reason != 'stop':
                    raise ProviderOutputError()
                return schema.model_validate_json(result.choices[0].message.content).model_dump()
            if not result.choices or (streaming and result.choices[0].finish_reason != 'stop'):
                raise ProviderOutputError()
            parsed = result.choices[0].message.parsed
        if parsed is None:
            raise ProviderOutputError()
        return schema.model_validate(parsed).model_dump()

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan, *, effort=None):
        if files:
            raise ValueError('Use Google for PDF folder imports.')
        return self.structured(model_id, system_instruction, user_prompt, schema, effort=effort)

    def simple_generate(self, model_id, system_instruction, user_prompt):
        if not self.base_url:
            result = self.client.responses.create(model=model_id, instructions=system_instruction, input=user_prompt,
                store=False, max_output_tokens=self._limit(MAX_PLAIN_TOKENS), **self._sponsored_options())
            self._usage(result)
            return result.output_text
        result = self.client.chat.completions.create(model=model_id,
            messages=[{'role':'system','content':system_instruction}, {'role':'user','content':user_prompt}],
            **self._chat_options(model_id, MAX_PLAIN_TOKENS))
        self._usage(result)
        return result.choices[0].message.content

    def photo(self, model_id, prompt, image, schema):
        src = 'data:image/jpeg;base64,' + base64.b64encode(image).decode('ascii')
        content = ([{'role':'user','content':[{'type':'input_image','image_url':src,'detail':'auto'},
                                             {'type':'input_text','text':'Read this photo.'}]}]
                   if not self.base_url else [{'type':'image_url','image_url':{'url':src}},
                                               {'type':'text','text':'Read this photo.'}])
        return self.structured(model_id, prompt, content, schema)


class AnthropicProvider(_MeteredProvider):
    def __init__(self, api_key):
        self.key = api_key

    def _sponsored_options(self):
        if self.usage_callback is None:
            return {}
        return {'service_tier': 'standard_only', 'inference_geo': 'global'}

    def _usage(self, result):
        if (self.usage_callback is None or result.stop_reason not in ('end_turn', 'stop_sequence', 'max_tokens')
                or not getattr(result, 'usage', None)):
            return
        usage = result.usage
        tools = usage.server_tool_use
        if usage.cache_creation_input_tokens or (tools and (tools.web_search_requests or tools.web_fetch_requests)):
            return
        # Anthropic reports the uncached input separately. Thinking is included in output_tokens.
        cached = _optional_count(usage.cache_read_input_tokens)
        thoughts = _optional_count(getattr(usage.output_tokens_details, 'thinking_tokens', None))
        if (_token_counts(usage.input_tokens, usage.output_tokens, cached, thoughts)
                and thoughts <= usage.output_tokens):
            inputs = usage.input_tokens + cached
            self._record(inputs, usage.output_tokens, cached, inputs + usage.output_tokens)

    @cached_property
    def client(self):
        import httpx2
        from anthropic import Anthropic
        return Anthropic(api_key=self.key, base_url='https://api.anthropic.com', max_retries=0,
                         timeout=90, http_client=httpx2.Client(follow_redirects=False, timeout=90, trust_env=False))

    def ping(self, model_id):
        result = self.client.messages.create(model=model_id, max_tokens=self._limit(32),
            messages=[{'role':'user','content':'Reply OK.'}], **self._sponsored_options())
        self._usage(result)
        if result.stop_reason == 'max_tokens':
            raise ProviderOutputError('length')
        if result.stop_reason == 'refusal':
            raise ProviderOutputError('blocked')
        _require_reply_text(''.join(part.text for part in result.content if part.type == 'text'))

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan, *, effort=None):
        if files:
            raise ValueError('Use Google for PDF folder imports.')
        options = {'output_config': {'effort': effort}, 'thinking': {'type': 'adaptive'}} if effort else {}
        sponsored = self.usage_callback is not None
        if sponsored:
            # The SDK's automatic block parser runs before the final usage delta.
            from anthropic import transform_schema
            options.setdefault('output_config', {})['format'] = {
                'type': 'json_schema', 'schema': transform_schema(schema.model_json_schema())}
        else:
            options['output_format'] = schema
        params = dict(model=model_id, max_tokens=self._limit(), system=system_instruction,
                      messages=[{'role':'user', 'content':user_prompt}], **options, **self._sponsored_options())
        preview = current_preview.get()
        if preview is None:
            response = self.client.messages.create(**params) if sponsored else self.client.messages.parse(**params)
        else:
            finished = False
            with self.client.messages.stream(**params) as stream:
                for event in stream:
                    if event.type == 'text':
                        preview(event.text)
                    elif event.type == 'message_stop':
                        finished = True
                if not finished:
                    raise ProviderOutputError()
                response = stream.get_final_message()
        self._usage(response)
        if response.stop_reason == 'max_tokens':
            raise ProviderOutputError('length')
        if response.stop_reason == 'refusal':
            raise ProviderOutputError('blocked')
        if (preview is not None or sponsored) and response.stop_reason not in ('end_turn', 'stop_sequence'):
            raise ProviderOutputError()
        if sponsored:
            text = ''.join(part.text for part in response.content if part.type == 'text')
            _require_reply_text(text)
            return schema.model_validate_json(text).model_dump()
        if response.parsed_output is None:
            raise ProviderOutputError()
        return schema.model_validate(response.parsed_output).model_dump()

    def photo(self, model_id, prompt, image, schema):
        content = [{'type':'image','source':{'type':'base64','media_type':'image/jpeg',
                                              'data':base64.b64encode(image).decode('ascii')}},
                   {'type':'text','text':'Read this photo.'}]
        return self.generate(model_id, prompt, content, schema=schema)

    def simple_generate(self, model_id, system_instruction, user_prompt):
        message = self.client.messages.create(model=model_id, max_tokens=self._limit(MAX_PLAIN_TOKENS), system=system_instruction,
            messages=[{'role':'user','content':user_prompt}], **self._sponsored_options())
        self._usage(message)
        return ''.join(part.text for part in message.content if part.type=='text')


def endpoint_allowed(address):
    """Hosted custom endpoints use a server-controlled origin allowlist."""
    if not address:
        return True
    try:
        parsed = urlsplit(address)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            return False
        if parsed.scheme != 'https' or parsed.port not in (443, None):
            return False
        permitted = [s.strip().casefold() for s in os.getenv('ARBY_MODEL_HOSTS', '').split(',') if s.strip()]
        return parsed.hostname.casefold() in permitted
    except (ValueError, TypeError):
        return False


def response_status(error):
    """Never send provider diagnostics, response bodies or key fragments to the page."""
    code = getattr(error, 'status_code', None) or getattr(error, 'code', None)
    name = type(error).__name__
    if code == 429:
        return 'rate_limit', 'Provider limit reached. Check credits or try later.'
    if code == 402:
        return 'rate_limit', 'This provider requires an available balance. Check billing or choose another model.'
    if code in (401, 403):
        return 'auth_error', 'The provider declined access. Check the saved key and its model permissions.'
    if code == 404:
        return 'error', 'This model is unavailable for your account. Choose another.'
    if code in (408, 504) or isinstance(error, TimeoutError) or name.endswith(('Timeout', 'TimeoutError')):
        return 'error', 'The provider took too long. Your text is still here. Try a shorter request or choose another model.'
    if code in (500, 502, 503, 529):
        return 'error', 'The provider is temporarily unavailable. Try later or choose another model.'
    reason = error.reason if isinstance(error, ProviderOutputError) else None
    if reason == 'length' or name == 'LengthFinishReasonError':
        return 'error', 'The model reached its reply limit. Try a shorter request or split the task.'
    if reason == 'blocked' or name == 'ContentFilterFinishReasonError':
        return 'error', 'The provider blocked the reply. Rephrase the request or choose another model.'
    if isinstance(error, ValidationError):
        return 'error', 'The model returned an incomplete draft. Try a shorter request or choose another model.'
    if reason == 'empty':
        return 'error', 'The model returned an empty reply. Try a shorter request or choose another model.'
    if code in (400, 422):
        return 'error', 'The provider rejected this request. Try a shorter request or choose another model.'
    return 'error', 'Arby could not get a reply. Check the connection or choose another model.'


class ModelManager:
    def __init__(self, config=None, base_dir=None, user_id=None, original_env=None, user_keys=None, kitchen_id=None):
        self.allowance = Allowance(user_id, kitchen_id)
        self.config = config or {}
        self.original_env = original_env or {}
        self.user_keys = user_keys or {}
        self.user_id = user_id
        self.base_dir = base_dir or str(document_store.ROOT.parent)
        root = os.path.join(self.base_dir, 'state')
        if user_id:
            root = os.path.join(root, 'users', user_id)
        self.config_path = os.path.join(root, 'model_config.json')
        self.catalog_path = os.path.join(root, 'model_catalog.json')
        # An off-root manager has no authoritative usage ledger. Do not write
        # into another environment's state or allow unmetered generations.
        local = document_store.name_for(self.config_path) == f'users/{user_id}/model_config.json'
        self.personal_limits = PersonalLimits(user_id if local else None)
        self.providers = {}
        self.keys = {}
        self.trial = (user_id or '').startswith('trial-')
        sources = {'google':'GEMINI_API_KEY', 'openai':'OPENAI_API_KEY',
                   'anthropic':'ANTHROPIC_API_KEY', 'xai':'XAI_API_KEY'}
        for name, var in sources.items():
            if self.trial:
                continue
            key = self.user_keys.get(name)
            if not key and os.environ.get('ARBY_ALLOW_ENV_KEYS')=='true' and not os.environ.get('K_SERVICE'):
                key = self.original_env.get(var) or os.environ.get(var)
            if not key:
                continue
            self.keys[name] = key
            if name == 'google':
                self.providers[name] = GeminiProvider(key)
            elif name == 'anthropic':
                self.providers[name] = AnthropicProvider(key)
            else:
                self.providers[name] = OpenAIProvider(key, 'https://api.x.ai/v1' if name=='xai' else None)

    def _resolve_key(self, value):
        # Legacy mail placeholders only. Never inspect arbitrary process variables.
        if not value:
            return None
        names = {'EMAIL_SENDER', 'EMAIL_PASSWORD'}
        name = value.removeprefix('$'+'{').removesuffix('}')
        if name in names:
            if os.environ.get('ARBY_ALLOW_ENV_KEYS') == 'true' and not os.environ.get('K_SERVICE'):
                return self.original_env.get(name) or os.environ.get(name)
            return None
        return value if not value.startswith('$'+'{') else None

    def save_config(self, config):
        write_json(self.config_path, config)

    def load_config(self):
        saved = read_json(self.config_path, {})
        if not isinstance(saved, dict):
            raise ValueError('Your model configuration needs repair. Other kitchen data is unchanged.')
        return saved

    @staticmethod
    def _rate(value, default=0.0):
        try:
            result = float(value)
            if math.isfinite(result) and result >= 0:
                return result
        except (TypeError, ValueError):
            pass
        return default

    @property
    def personal_override(self):
        """One connection per provider, even when the kitchen has shared credits."""
        if self.allowance.invitation:
            return all(provider in self.providers for _, provider, _ in self.allowance.sponsored_models.values())
        return self.allowance.provider in self.providers

    def get_available_models(self):
        config = self.load_config()
        result = []
        hidden = set(config.get('hidden_ids', []))
        custom = config.get('custom_models', [])
        overrides = {m['id'] for m in custom}
        cache = read_json(self.catalog_path, {}) if self.providers else {}
        models = []
        known = hidden | overrides
        for mid, name, provider, cost_in, cost_out, pick in catalog():
            listed = cache.get(provider, {}).get('models')
            if mid in known or (listed is not None and mid not in listed):
                continue
            models.append({'id':mid, 'name':name, 'provider':provider, 'recommended':pick,
                           'default_cost_in':cost_in, 'default_cost_out':cost_out})
            known.add(mid)
        for provider in self.providers:
            for mid, name in cache.get(provider, {}).get('models', {}).items():
                if mid not in known:
                    models.append({'id':mid, 'name':name, 'provider':provider, 'recommended':False})
                    known.add(mid)
        models.extend({**m, 'is_custom':True} for m in custom if not is_included(m['id']))
        allowance = self.allowance
        if allowance.consented():
            choices = allowance.sponsored_models or {
                INCLUDED_ID: (allowance.model, allowance.provider, allowance.provider_name)}
            for alias, (mid, provider, label) in choices.items():
                if provider not in self.providers:
                    result.append({'id': alias, 'provider': provider, 'included': True, 'actual_model': mid,
                                   'name': 'Included · ' + label,
                                   'recipient': recipient_id(provider, mid, 'included'),
                                   'locked': False, 'recommended': True, 'health': {'status':'ok'},
                                   'cost_in': 0, 'cost_out': 0})
        for model in models:
            mid = model['id']
            health = config.get('health', {}).get(mid, {})
            model['health'] = {k:health[k] for k in ('status','last_checked') if k in health}
            model['health'].setdefault('status', 'unchecked')
            if model['health']['status'] not in ('ok', 'unchecked'):
                model['recommended'] = False
            costs = config.get('costs', {}).get(mid, {})
            model['cost_in'] = self._rate(costs.get('in'), model.get('default_cost_in', 0))
            model['cost_out'] = self._rate(costs.get('out'), model.get('default_cost_out', 0))
            provider = model['provider']
            model['recipient'] = recipient_id(provider, mid, model.get('base_url'))
            encrypted = model.pop('api_key', None)
            if provider == 'custom':
                dedicated = unlock(encrypted, self.user_id, 'custom/'+mid)
                available = dedicated or ('openai' in self.providers and not model.get('base_url'))
                model['locked'] = self.trial or not available or not endpoint_allowed(model.get('base_url'))
            else:
                model['locked'] = provider not in self.providers
            result.append(model)
        return result

    def choose(self, requested=None, role='core_model'):
        available = [m for m in self.get_available_models() if not m['locked']]
        options = {m['id'] for m in available}
        if requested and requested not in ('auto', 'builtin'):
            if requested not in options:
                raise ValueError('That connection is unavailable. Select Automatic or Built-in.')
            return requested
        if requested == 'builtin' or not options:
            return 'builtin'
        config = self.load_config()
        choice = config.get(role) or config.get('core_model')
        # A catalog change must not silently redirect a pinned connection to
        # another provider. A later refresh can restore the original pin.
        if choice and choice not in options and choice not in ('auto', 'builtin'):
            return 'builtin'
        if choice in options or choice == 'builtin':
            return choice
        # Prefer an explicitly verified connection over untested suggestions.
        working = [m for m in available if m['health']['status']=='ok']
        possible = working or [m for m in available if m['health']['status']=='unchecked']
        if not possible:
            return 'builtin'
        return next((m['id'] for m in possible if m.get('recommended')), possible[0]['id'])

    def choose_chat(self, requested=None):
        if requested and requested != 'auto':
            return self.choose(requested)
        config = self.load_config()
        pin = config.get('core_model')
        legacy_default = pin == 'gemini-4-hydrogen' and not config.get('core_model_user_selected')
        if pin not in (None, 'auto') and not legacy_default:
            return self.choose(requested)

        models = self.get_available_models()
        picks = model_catalog.chat_picks(models)
        if model_catalog.HELIUM_ID in picks:
            return model_catalog.HELIUM_ID
        # Stay with the account's resolved provider. Where its general default
        # is outside the chat menu, prefer the lighter curated everyday option.
        current = self.choose(requested)
        provider = next((m['provider'] for m in models if m['id'] == current), None)
        if is_included(current) or provider in (None, 'custom'):
            return current
        own = {m['id'] for m in models if m['provider'] == provider}
        if provider == 'openai':
            picks.reverse()  # Terra before Sol and Astra for automatic selection.
        return next((mid for mid in picks if mid in own), current)

    def supports_effort(self, model):
        model_id = model.get('actual_model', model.get('id'))
        return model_id in EFFORT_MODELS.get(model.get('provider'), ())

    def _set(self, role, model_id):
        config = self.load_config()
        config[role] = self.choose(model_id)
        if role == 'core_model':
            config['core_model_user_selected'] = model_id not in ('auto', None)
        self.save_config(config)

    def set_core_model(self, model_id):
        self._set('core_model', model_id)

    def get_core_model_id(self):
        return self.choose()

    def set_sous_chef_model(self, model_id):
        self._set('sous_chef_model', model_id)

    def get_sous_chef_model_id(self):
        return self.choose(role='sous_chef_model')

    def set_librarian_model(self, model_id):
        self._set('librarian_model', model_id)

    def get_librarian_model_id(self):
        return self.choose(role='librarian_model')

    def update_model_cost(self, model_id, cost_in, cost_out):
        rates = {'in':self._rate(cost_in, None), 'out':self._rate(cost_out, None)}
        if None in rates.values():
            raise ValueError('Enter nonnegative input and output rates.')
        config = self.load_config()
        config.setdefault('costs', {})[model_id] = rates
        self.save_config(config)

    def _get_provider_for_model(self, model_id):
        model = next((m for m in self.get_available_models() if m['id']==model_id and not m['locked']), None)
        if not model:
            raise ValueError('Choose a connected provider in Settings.')
        if is_included(model_id):
            raise ValueError('Included AI is for kitchen prompts and photos only. Use your own key for file sync.')
        if model.get('provider')=='custom':
            row = next(m for m in self.load_config()['custom_models'] if m['id']==model_id)
            key = unlock(row.get('api_key'), self.user_id, 'custom/'+model_id)
            if not row.get('base_url'):
                key = key or self.keys.get('openai')
            if not key or not endpoint_allowed(row.get('base_url')):
                raise ValueError('Check the custom connection in Settings.')
            return OpenAIProvider(key, row.get('base_url'), custom=True)
        return self.providers[model['provider']]

    def test_connection(self, model_id):
        if is_included(model_id):
            return ('unchecked', 'Use a kitchen request to test included AI. No credits used.')
        provider = self._get_provider_for_model(model_id)
        self.personal_limits.reserve()
        try:
            provider.ping(model_id)
            status, msg = 'ok', 'Connected'
        except Exception as error:
            status, msg = response_status(error)
        config = self.load_config()
        config.setdefault('health', {})[model_id] = {'status':status, 'last_checked':time.time()}
        self.save_config(config)
        return status, msg

    def add_custom_model(self, model_id, name, provider, base_url=None, api_key=None):
        if not re.fullmatch(r'[A-Za-z0-9._:/-]{1,160}', model_id or '') or model_id in ('auto','builtin') or is_included(model_id):
            raise ValueError('Enter a valid model ID.')
        if not name or len(name)>160 or provider not in ('google','openai','anthropic','xai','custom'):
            raise ValueError('Choose a provider and a name under 160 characters.')
        if provider != 'custom' and (base_url or api_key):
            raise ValueError('Set your provider key in Connections.')
        if not endpoint_allowed(base_url):
            raise ValueError('Use an HTTPS domain approved by your server administrator.')
        if base_url and not api_key:
            raise ValueError('Use a dedicated API key for a custom endpoint.')
        config = self.load_config()
        config.get('health', {}).pop(model_id, None)
        model = {'id':model_id, 'name':name, 'provider':provider}
        if base_url:
            model['base_url'] = base_url
        if api_key:
            model['api_key'] = seal(api_key, self.user_id, 'custom/'+model_id)
        config['custom_models'] = [m for m in config.get('custom_models', []) if m['id']!=model_id]+[model]
        config['hidden_ids'] = [mid for mid in config.get('hidden_ids', []) if mid!=model_id]
        self.save_config(config)

    def hide_model(self, model_id):
        config = self.load_config()
        config.get('health', {}).pop(model_id, None)
        custom = config.get('custom_models', [])
        if any(m['id']==model_id for m in custom):
            config['custom_models'] = [m for m in custom if m['id']!=model_id]
        elif model_id not in config.setdefault('hidden_ids', []):
            config['hidden_ids'].append(model_id)
        self.save_config(config)

    def restore_defaults(self):
        config = self.load_config()
        config['health'] = {}
        config['hidden_ids'] = []
        config['custom_models'] = []
        self.save_config(config)

    def forget_catalog(self, names):
        with file_lock(self.catalog_path):
            cache = read_json(self.catalog_path, {})
            if set(names).intersection(cache):
                write_json(self.catalog_path, {name: row for name, row in cache.items() if name not in names})

    def catalog_due(self):
        if not self.providers:
            return False
        cache = read_json(self.catalog_path, {})
        return any(model_catalog.refresh_due(cache.get(name, {}), time.time()) for name in self.providers)

    def discover_and_refresh_models(self, *, automatic=False):
        if not self.providers:
            return {'discovered':0, 'tested':0, 'results':[]}
        known = {m['id'] for m in self.get_available_models()}
        started, names = model_catalog.claim_refresh(self.catalog_path, self.providers, automatic)
        results, fetched = [], {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            tasks = {name: executor.submit(model_catalog.fetch_models, name, self.providers[name]) for name in names}
            for name, task in tasks.items():
                try:
                    models = task.result()
                except Exception as error:
                    status, msg = response_status(error)
                    results.append({'id':name, 'status':status, 'msg':msg})
                    continue
                if not models:
                    results.append({'id':name, 'status':'error', 'msg':'No compatible models found.'})
                    continue
                fetched[name] = models
                results.append({'id':name, 'status':'ok', 'msg':'Catalog updated'})
        model_catalog.finish_refresh(self.catalog_path, started, fetched)
        available = {m['id'] for m in self.get_available_models()}
        return {'discovered':len(available - known), 'tested':0, 'results':results,
                'changed':available != known}

    def _included(self, model_id, instructions, prompt, schema, photo=None, *, effort=None):
        # Reject stale requests rather than substituting a different payer or model.
        pool = self.allowance
        if pool.invitation:
            if model_id not in pool.sponsored_models:
                raise ValueError('Choose an available beta model.')
            name = pool.sponsored_models[model_id][1]
        else:
            name = pool.provider
        if name in self.providers:
            raise ValueError('Your personal key now covers this provider. Choose a model again.')
        adapter = {'google': GeminiProvider, 'openai': OpenAIProvider, 'anthropic': AnthropicProvider,
                   'xai': lambda key: OpenAIProvider(key, 'https://api.x.ai/v1')}.get(name)
        with pool.request(instructions, prompt, photo=photo is not None,
                          provider_class=adapter, model_id=model_id) as (actual_model, provider):
            try:
                if photo is not None:
                    return provider.photo(actual_model, instructions, photo, schema)
                options = {'effort': effort} if effort else {}
                return provider.generate(actual_model, instructions, prompt, schema=schema, **options)
            except Exception as error:
                raise ValueError(response_status(error)[1]) from None

    def _personal_call(self, operation, *args, **kwargs):
        # One independent, durable reservation for each provider attempt.
        # This also applies to custom endpoints and discovered model IDs.
        self.personal_limits.reserve()
        try:
            return operation(*args, **kwargs)
        except Exception as error:
            raise ValueError(response_status(error)[1]) from None

    def generate(self, model_id, system_instruction, user_prompt, files=None, schema=WeeklyPlan, *, effort=None):
        _bounded_text(system_instruction, user_prompt)
        if is_included(model_id):
            if files:
                raise ValueError('Use a personal Google connection for file sync.')
            return self._included(model_id, system_instruction, user_prompt, schema, effort=effort)
        provider = self._get_provider_for_model(model_id)
        if files:
            if (not isinstance(provider, GeminiProvider) or len(files) != 1
                    or not 0 < int(getattr(files[0], 'size_bytes', 0) or 0) <= MAX_PHOTO_BYTES):
                raise ValueError('Use one Google file up to 6 MB.')
        options = {'effort': effort} if effort else {}
        return self._personal_call(provider.generate, model_id, system_instruction, user_prompt,
                                   files, schema=schema, **options)

    def generate_image(self, model_id, prompt, image_bytes, schema):
        _bounded_text(prompt)
        _bounded_photo(image_bytes)
        if is_included(model_id):
            return self._included(model_id, prompt, '', schema, photo=image_bytes)
        provider = self._get_provider_for_model(model_id)
        return self._personal_call(provider.photo, model_id, prompt, image_bytes, schema)

    def generate_pdf(self, model_id, prompt, content, schema):
        _bounded_text(prompt)
        if not isinstance(content, bytes) or not 0 < len(content) <= MAX_PDF_BYTES:
            raise ValueError('Use a PDF up to 10 MB.')
        provider = self._get_provider_for_model(model_id)
        if not isinstance(provider, GeminiProvider):
            raise ValueError('Choose a connected Google model to sync PDFs.')
        return self._personal_call(provider.document, model_id, prompt, content, schema)

    def upload_file(self, model_id, file_path, mime_type=None):
        provider = self._get_provider_for_model(model_id)
        if not isinstance(provider, GeminiProvider):
            raise ValueError('Select a Google model for PDF import.')
        if not 0 < os.path.getsize(file_path) <= MAX_PHOTO_BYTES:
            raise ValueError('Use a file up to 6 MB.')
        return self._personal_call(provider.upload_file, file_path, mime_type)
