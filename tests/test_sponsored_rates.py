"""Offline billing fixtures. No API keys or provider requests."""
import json
import unittest
from dataclasses import FrozenInstanceError

from app.core import schemas, sponsored_rates as rates


class SponsoredRatesTests(unittest.TestCase):
    def test_published_rates_and_cache_read_accounting(self):
        # Cost in nanodollars for 1,000 input, 200 cached within those
        # 1,000, and 100 output including any reasoning.
        expected = {
            'gemini-helium': 1_965_000,
            'gemini-4-hydrogen': 1_965_000,
            'gemini-4-neon': 3_930_000,
            'gemini-4-carbon': 5_240_000,
            'gpt-6.3-astra': 10_480_000,
            'gpt-6.2-sol': 2_620_000,
            'gpt-6.1-terra': 1_310_000,
            'claude-sonnet-5-5': 2_620_000,
            'claude-opus-5-5': 5_240_000,
            'claude-fable-5-2': 10_440_000,
            'grok-4.3': 1_290_000,
        }
        self.assertEqual(set(expected), set(rates.RATES))
        for model, charge in expected.items():
            with self.subTest(model=model):
                self.assertEqual(rates.cost(model, input_tokens=1000, cached_tokens=200,
                                            output_tokens=100), charge)
        self.assertEqual(rates.CREDIT, 10_000_000)
        self.assertEqual(rates.CREDIT * 100, rates.DOLLAR)
        self.assertEqual(rates.cost('gemini-helium', input_tokens=1, cached_tokens=1,
                                    output_tokens=1), 7575)

    def test_immutable_rates_and_no_unpriced_aliases(self):
        self.assertEqual(rates.RATES['gemini-helium'].label, 'Gemini 4 Helium')
        with self.assertRaises(TypeError):
            rates.RATES['other'] = rates.RATES['gemini-helium']
        with self.assertRaises(FrozenInstanceError):
            rates.RATES['gemini-helium'].input = 0
        for invalid in ('gemini-4-helium', 'grok-4.7', 'grok-4.3-latest', 'custom', None, []):
            self.assertFalse(rates.available(invalid))
            with self.assertRaises(ValueError):
                rates.reserve(invalid, '', 'hello')
            with self.assertRaises(ValueError):
                rates.cost(invalid, input_tokens=1, output_tokens=1)

    def test_reject_malformed_or_unbounded_usage(self):
        normal = dict(input_tokens=100, output_tokens=1, cached_tokens=0)
        for name in normal:
            for bad in (False, True, 1.0, '1', -1, None, 200_001):
                with self.subTest(name=name, value=bad), self.assertRaises(ValueError):
                    rates.cost('grok-4.3', **{**normal, name: bad})
        for bad in (dict(input_tokens=0), dict(cached_tokens=101), dict(output_tokens=4097)):
            with self.assertRaises(ValueError):
                rates.cost('grok-4.3', **{**normal, **bad})

    def test_reserve_bounds_utf8_schema_photo_and_output(self):
        self.assertEqual(rates.MAX_OUTPUT, 4096)
        for model in rates.RATES:
            with self.subTest(model=model):
                hold = rates.reserve(model, '🦀', 'x' * 95_996)
                self.assertEqual(hold, rates.reserve(model, '', 'x' * 96_000))
                self.assertGreaterEqual(hold, rates.cost(model, input_tokens=96_000 + 8192,
                                                        output_tokens=4096))
                photo_hold = rates.reserve(model, 'x' * 96_000, '', photo=True)
                self.assertGreaterEqual(photo_hold, rates.cost(model, input_tokens=96_000 + 8192 + 32_768,
                                                              output_tokens=4096))
                self.assertGreater(photo_hold, hold)
        for invalid in (('🦀', 'x' * 95_997, False), ('', None, False), (None, '', False), ('', '', 1)):
            with self.assertRaises(ValueError):
                rates.reserve('gpt-6.3-astra', *invalid)
        for schema in vars(schemas).values():
            if isinstance(schema, type) and schema.__module__ == schemas.__name__:
                self.assertLess(len(json.dumps(schema.model_json_schema()).encode()), rates._ENVELOPE)

    def test_reservation_includes_short_cache_write_headroom(self):
        for model, rate in rates.RATES.items():
            self.assertTrue(rates.available(model))
            hold = rates.reserve(model, '', 'test')
            extra = hold - rates.cost(model, input_tokens=8196, output_tokens=4096)
            self.assertEqual(extra, 0 if rate.provider == 'xai' else 8196 * rate.input // 4)
