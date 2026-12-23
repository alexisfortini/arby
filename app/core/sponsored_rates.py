"""Arby-paid requests only. All money is integer USD nanodollars.

Only standard, short-context, global API calls without paid tools, priority
routing or paid cache writes are covered. Never import prices from a user's
model settings or use prefix matching for newly discovered models.
"""
from dataclasses import dataclass
from types import MappingProxyType

from app.core.model_catalog import HELIUM_ID, HELIUM_LABEL


DOLLAR = 1_000_000_000
CREDIT = DOLLAR // 100
MAX_OUTPUT = 4096
MAX_INPUT_BYTES = 96_000
# Includes wrapper text, role tokens and the structured response schema.
_ENVELOPE = 8192
# One JPEG normalized to at most 2048 x 2048 by app.web.images.photo_bytes.
_PHOTO = 32_768
# Stay below the lowest long-context threshold (Grok, 200k) even with output.
_MAX_INPUT = MAX_INPUT_BYTES + _ENVELOPE + _PHOTO


@dataclass(frozen=True)
class Rate:
    provider: str
    label: str
    input: int
    output: int
    cached: int


# Reviewed 2026-12-23. USD per million tokens × 1,000 = nanodollars per token.
RATES = MappingProxyType({
    # https://ai.google.dev/gemini-api/docs/pricing
    HELIUM_ID: Rate('google', HELIUM_LABEL, 1500, 7500, 75),
    'gemini-4-neon': Rate('google', 'Gemini 4 Neon', 3000, 15000, 150),
    'gemini-4-hydrogen': Rate('google', 'Gemini 4 Hydrogen', 1500, 7500, 75),
    'gemini-4-carbon': Rate('google', 'Gemini 4 Carbon', 4000, 20000, 200),
    # https://developers.openai.com/api/docs/pricing/
    'gpt-6.3-astra': Rate('openai', 'GPT-6.3 Astra', 8000, 40000, 400),
    'gpt-6.2-sol': Rate('openai', 'GPT-6.2 Sol', 2000, 10000, 100),
    'gpt-6.1-terra': Rate('openai', 'GPT-6.1 Terra', 1000, 5000, 50),
    # https://platform.claude.com/docs/en/about-claude/pricing
    'claude-sonnet-5-5': Rate('anthropic', 'Claude Sonnet 5.5', 2000, 10000, 100),
    'claude-opus-5-5': Rate('anthropic', 'Claude Opus 5.5', 4000, 20000, 200),
    'claude-fable-5-2': Rate('anthropic', 'Claude Fable 5.2', 8000, 40000, 200),
    # https://docs.grok.com/developers/models/grok-4.3
    # https://docs.grok.com/developers/rest-api-reference/inference/chat-completions
    # The completion cap excludes reasoning. Only allow Grok 4.3 with
    # reasoning_effort pinned to 'none' by the adapter. Grok 4.7 lacks 'none'.
    'grok-4.3': Rate('xai', 'Grok 4.3', 1250, 2500, 200),
})


def available(model_id):
    """Accept only model IDs with reviewed standard pricing."""
    return isinstance(model_id, str) and model_id in RATES


def _rate(model_id):
    if not available(model_id):
        raise ValueError('Included pricing is unavailable for this model.')
    return RATES[model_id]


def cost(model_id, *, input_tokens, output_tokens, cached_tokens=0):
    """Settle a metered request. Input includes cache reads, output includes reasoning."""
    rate = _rate(model_id)
    if (any(type(n) is not int for n in (input_tokens, output_tokens, cached_tokens))
            or not 0 < input_tokens <= _MAX_INPUT
            or not 0 <= cached_tokens <= input_tokens
            or not 0 <= output_tokens <= MAX_OUTPUT):
        raise ValueError('Cannot reconcile included model usage.')
    return ((input_tokens - cached_tokens) * rate.input
            + cached_tokens * rate.cached + output_tokens * rate.output)


def reserve(model_id, instructions, prompt, photo=False):
    """Hold enough for one capped call, without assuming any cache hits."""
    rate = _rate(model_id)
    if (not isinstance(instructions, str) or not isinstance(prompt, str)
            or type(photo) is not bool):
        raise ValueError('Invalid included AI request.')
    size = len(instructions.encode('utf-8')) + len(prompt.encode('utf-8'))
    if size > MAX_INPUT_BYTES:
        raise ValueError('This request is too large for included AI. Split it or turn off extra sources.')
    # Budget one token per UTF-8 byte plus protocol/schema overhead. Retain
    # headroom for an unexpected standard 1.25x cache write. Paid writes are
    # disabled in the adapters and must never settle as ordinary input.
    # https://ai.google.dev/gemini-api/docs/caching?generate-content=true
    # https://developers.openai.com/api/docs/guides/prompt-caching/
    tokens = size + _ENVELOPE + (_PHOTO if photo else 0)
    input_hold = tokens * rate.input
    if rate.provider != 'xai':
        input_hold = (input_hold * 5 + 3) // 4
    return input_hold + MAX_OUTPUT * rate.output
