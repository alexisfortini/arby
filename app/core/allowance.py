"""Personal request caps and household allowance for invited tests.

A debit is committed before the external call, independently of any kitchen
transaction. Failures count against personal limits. Included credits are
refunded on failure but still count as attempts. Both meters omit prompts,
keys and responses.
"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
import json
import os
import re
from app.core import document_store

INCLUDED_ID = 'arby-included'
PROVIDERS = {
    'google': ('Google', 'gemini-3.5-flash-lite'),
    'openai': ('OpenAI', 'gpt-6-luna'),
    'anthropic': ('Anthropic', 'claude-haiku-5-5'),
}
LIMITS = {'free': 5, 'pro': 60, 'personal': 0}
DEFAULT = {'used': 0, 'attempts': 0}


def period():
    return datetime.now(timezone.utc).strftime('%Y-%m')


def units(instructions, prompt, photo=False):
    size = len((str(instructions) + str(prompt)).encode('utf-8'))
    if size > 96000:
        raise ValueError('This request is too large for included AI. Split it or turn off extra sources.')
    return max(1, (size + 31999) // 32000) + int(photo)


def _identity(value):
    return bool(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,90}', value)
                and not value.startswith('trial-'))


class PersonalLimitError(ValueError):
    """Safe to display. No provider request was sent for this attempt."""


def _utc_day():
    return datetime.now(timezone.utc).date().isoformat()


class PersonalLimits:
    """A single counter per paying member, across keys, kitchens and models.

    Keep the settings and the counters in the same transactional document.
    Changing the limits or replacing a connection must not reset the counts.
    No refund is safe on a timeout, since the provider may already have billed.
    """
    MAX_DAILY = 10
    MAX_MONTHLY = 30
    UNAVAILABLE = 'Personal AI limits could not be verified. Use Built-in or try again later.'

    def __init__(self, user_id):
        self.name = f'users/{user_id}/personal_ai_limits.json' if _identity(user_id) else None

    @staticmethod
    def _limit(value, maximum):
        if isinstance(value, str) and re.fullmatch(r'[0-9]{1,2}', value):
            value = int(value)
        if type(value) is not int or not 0 <= value <= maximum:
            raise PersonalLimitError(f'Enter a whole number from 0 to {maximum}.')
        return value

    def _read(self, work):
        if not self.name:
            raise PersonalLimitError('Sign in to use personal AI connections.')
        # A misconfigured Cloud Run revision must not create a fresh per-instance
        # SQLite meter each time it scales up or starts from cold.
        backend = document_store.backend()
        if backend not in ('sqlite', 'firestore') or (os.getenv('K_SERVICE') and backend != 'firestore'):
            raise PersonalLimitError(self.UNAVAILABLE)
        raw = work.read(self.name, lambda: None)
        day = _utc_day()
        if raw is None and work.reads[self.name][0] is None:
            return dict(day=day, daily=self.MAX_DAILY, monthly=self.MAX_MONTHLY, today=0, used=0)
        # A corrupt or removed ledger must never silently start a new budget.
        row = json.loads(raw)
        if (not isinstance(row, dict) or set(row) != {'day', 'daily', 'monthly', 'today', 'used'}
                or date.fromisoformat(row['day']).isoformat() != row['day'] or row['day'] > day
                or any(type(row[key]) is not int for key in ('daily', 'monthly', 'today', 'used'))
                or not 0 <= row['daily'] <= self.MAX_DAILY
                or not 0 <= row['monthly'] <= self.MAX_MONTHLY
                or not 0 <= row['today'] <= self.MAX_DAILY
                or not row['today'] <= row['used'] <= self.MAX_MONTHLY):
            raise PersonalLimitError(self.UNAVAILABLE)
        if day != row['day']:
            row['today'] = 0
            if day[:7] != row['day'][:7]:
                row['used'] = 0
            row['day'] = day
        return row

    def _view(self, row, available=True):
        today = max(0, row['daily'] - row['today'])
        month = max(0, row['monthly'] - row['used'])
        return dict(row, available=available, max_daily=self.MAX_DAILY, max_monthly=self.MAX_MONTHLY,
                    remaining_today=today, remaining_month=month, left=min(today, month),
                    paused=not row['daily'] or not row['monthly'])

    def status(self):
        # Keep the rest of the kitchen usable even if this meter is unavailable.
        try:
            return self._view(self._read(document_store.UnitOfWork()))
        except Exception:
            return self._view(dict(day=_utc_day(), daily=0, monthly=0, today=0, used=0), available=False)

    @staticmethod
    def _require(view, count):
        if not view['available']:
            raise PersonalLimitError(PersonalLimits.UNAVAILABLE)
        if type(count) is not int or count < 1:
            raise PersonalLimitError('Choose at least one model to test.')
        if view['paused']:
            raise PersonalLimitError('Personal AI is paused. Use Built-in or review your limits in Settings.')
        if count > view['left']:
            when = 'month' if count > view['remaining_month'] else 'day'
            remaining = view['left']
            noun = 'request' if remaining == 1 else 'requests'
            raise PersonalLimitError(f'Personal AI limit for this UTC {when}. '
                                     f'{remaining} {noun} left. Choose Built-in or review Settings.')

    def check(self, count=1):
        """Optional preflight for a group. Each real call still needs reserve()."""
        self._require(self.status(), count)

    def _change(self, *, limits=None, count=None, allow_increase=True):
        for _ in range(5):
            try:
                work = document_store.UnitOfWork()
                row = self._read(work)
                if limits is not None:
                    if allow_increase is not True and (limits[0] > row['daily'] or limits[1] > row['monthly']):
                        raise PersonalLimitError('Confirm your password before raising a limit.')
                    row['daily'], row['monthly'] = limits
                else:
                    self._require(self._view(row), count)
                    row['today'] += count
                    row['used'] += count
                work.write(self.name, json.dumps(row))
                work.commit()
                return self._view(row)
            except document_store.WriteConflict:
                continue
            except PersonalLimitError:
                raise
            except Exception:
                # A storage timeout may already have committed. Never retry it.
                raise PersonalLimitError(self.UNAVAILABLE) from None
        raise PersonalLimitError(self.UNAVAILABLE)

    def configure(self, daily, monthly, *, allow_increase=True):
        return self._change(limits=(self._limit(daily, self.MAX_DAILY),
                                    self._limit(monthly, self.MAX_MONTHLY)), allow_increase=allow_increase)

    def reserve(self, count=1):
        return self._change(count=count)


class Allowance:
    def __init__(self, user_id, kitchen_id):
        self.member = user_id
        self.kitchen = kitchen_id or user_id
        self.provider = os.getenv('ARBY_INCLUDED_PROVIDER', '')
        self.provider_name, self.model = PROVIDERS.get(self.provider, ('', ''))
        self.valid = _identity(self.member) and _identity(self.kitchen)
        # Server-side grant only. A plan comparison or StoreKit test cannot assign a grant.
        self.plan = 'beta'
        if self.valid:
            for tier in LIMITS:
                ids = os.environ.get('ARBY_AI_' + tier.upper() + '_KITCHENS', '').split(',')
                if self.kitchen in {entry.strip() for entry in ids}:
                    self.plan = tier
                    break
        self.limit = LIMITS.get(self.plan, 0)
        self.available = bool(self.limit and self.provider_name and os.environ.get('ARBY_INCLUDED_KEY'))
        self.permission = f'users/{self.member}/included_{self.kitchen}.json'

    def ledger(self, month):
        return f'users/{self.kitchen}/ai_usage_{month}.json'

    def _read(self, name):
        raw = document_store.read(name, lambda: None)
        return json.loads(raw) if raw else {}

    def consented(self):
        return self.available and self._read(self.permission).get('model') == self.model

    def status(self):
        month = period()
        bucket = self._read(self.ledger(month)) if self.available else {}
        used = bucket.get('used', 0)
        left = max(0, self.limit - used)
        enabled = self.consented()
        continued = enabled and self._read(self.permission).get('continue') == month
        return dict(plan=self.plan, available=self.available, enabled=enabled, used=used,
                    limit=self.limit, left=left, provider=self.provider_name, model=self.model,
                    warning=enabled and used >= self.limit * .8, continued=continued, month=month)

    def choose(self, action, model):
        if not self.valid or action not in ('enable', 'pause', 'continue'):
            raise ValueError('Choose an available AI option.')
        record = {}
        if action != 'pause':
            if not self.available or self.model != model:
                raise ValueError('Included AI has changed. Refresh to review the provider.')
            record['model'] = self.model
            if action == 'continue':
                if not self.consented():
                    raise ValueError('Review the provider before continuing.')
                record['continue'] = period()
        document_store.write(self.permission, json.dumps(record))

    def _reserve(self, month, count, refund=False):
        for attempt in range(5):
            try:
                return self._commit(month, count, refund)
            except document_store.WriteConflict:
                if attempt == 4:
                    raise

    def _commit(self, month, count, refund):
        # A separate optimistic transaction closes the two-tab race even when
        # an outer save later fails. No request cache for allowance decisions.
        work = document_store.UnitOfWork()
        name = self.ledger(month)
        current = json.loads(work.read(name, lambda: None) or 'null') or DEFAULT.copy()
        if refund:
            current['used'] = max(0, current['used'] - count)
        else:
            consent = json.loads(work.read(self.permission, lambda: None) or '{}')
            if not self.available or consent.get('model') != self.model:
                raise ValueError('Review the included provider in Settings → Arby Pro first.')
            left = self.limit - current['used']
            if left < count:
                raise ValueError(f'This needs {count} AI credits and {left} remain. Choose Built-in or use a shorter request.')
            if current['attempts'] >= 2 * self.limit + 5:
                raise ValueError('Many requests have failed this month. Use Built-in or contact support.')
            if current['used'] >= self.limit * .8 and consent.get('continue') != month:
                raise ValueError(f'{left} AI credits left. Confirm continued use in Settings → Arby Pro or choose Built-in.')
            current['used'] += count
            current['attempts'] += 1
        work.write(name, json.dumps(current))
        work.commit()

    @contextmanager
    def request(self, instructions, prompt, photo=False):
        if not self.available:
            raise ValueError('Included AI is unavailable. Use Built-in or connect a personal key.')
        count = units(instructions, prompt, photo)
        month = period()
        self._reserve(month, count)
        try:
            yield self.model
        except Exception:
            self._reserve(month, count, refund=True)
            raise
