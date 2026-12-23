"""Personal request caps and household allowance for invited tests.

Sponsored calls reserve a maximum before sending and reconcile provider usage.
Legacy included-key plans use fixed credits. Personal keys use attempt limits.
"""
from contextlib import contextmanager
from functools import partial
from datetime import date, datetime, timezone
import hashlib
import json
import os
import re
import secrets
from app.core import credentials, document_store, paths, sponsored_budget as budget, sponsored_rates as rates
from app.core.model_catalog import HELIUM_ID

INCLUDED_ID = 'arby-included'
PROVIDERS = {
    'google': ('Google', 'gemini-3.5-flash-lite'),
    'openai': ('OpenAI', 'gpt-6-luna'),
    'anthropic': ('Anthropic', 'claude-haiku-5-5'),
}
LIMITS = {'free': 5, 'pro': 60, 'personal': 0}
DEFAULT = {'used': 0, 'attempts': 0}
BETA_MODEL = HELIUM_ID
BETA_UNAVAILABLE = 'The beta AI allowance is unavailable. Choose Built-in or try again later.'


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


def beta_sponsor():
    """Opt in only on the isolated deployment. Keep hosted-key setups independent."""
    owner = os.getenv('ARBY_OWNER_ID')
    if (paths.BETA == 'rb2' and os.getenv('ARBY_PREVIEW_CHANNEL') == 'rb2'
            and os.getenv('ARBY_INCLUDED_PROVIDER') == 'google' and _identity(owner)
            and not os.getenv('ARBY_INCLUDED_KEY')):
        return owner


def _invitation(user_id):
    return f'users/{user_id}/beta_ai_grant.json'


def is_included(model_id):
    return model_id == INCLUDED_ID or (isinstance(model_id, str) and model_id.startswith(INCLUDED_ID + ':'))


LABELS = {'google': 'Google', 'openai': 'OpenAI', 'anthropic': 'Anthropic', 'xai': 'xAI'}


def _connections(work, owner):
    # Only the server can use these keys. Replacements require a fresh grant.
    raw = work.read(f'users/{owner}/preferences.json', lambda: None)
    keys = json.loads(raw or '{}').get('api_keys', {})
    return {name: keys[name] for name in LABELS
            if isinstance(keys.get(name), str) and keys[name].startswith(credentials.PREFIX)}


def _pins(connections):
    return {name: hashlib.sha256(value.encode()).hexdigest() for name, value in connections.items()}


def _offered(work, owner, connections):
    raw = work.read(f'users/{owner}/model_catalog.json', lambda: None)
    catalog = json.loads(raw or '{}')
    choices = []
    for mid, rate in rates.RATES.items():
        listed = catalog.get(rate.provider, {}).get('models')
        if (rate.provider in connections and rates.available(mid)
                and (listed is None or mid in listed)):
            choices.append(mid)
    return choices


def _names(choices):
    return ', '.join(dict.fromkeys(LABELS[rates.RATES[mid].provider] for mid in choices))


def _offer_id(pins, choices):
    return hashlib.sha256(json.dumps([pins, choices, budget.PERSON, budget.POOL], sort_keys=True).encode()).hexdigest()


def beta_dashboard(owner, accounts):
    if not owner or owner != beta_sponsor():
        return None
    work = document_store.UnitOfWork()
    connections = _connections(work, owner)
    pins = _pins(connections)
    choices = _offered(work, owner, connections)
    try:
        ledger = budget.Budget(work, period())
        view = ledger.view()
    except Exception:
        # Keep revocation available even during a meter outage.
        ledger, view = None, dict(paused=True)
    for account in accounts:
        member = account['user'].id
        if _identity(member) and member != owner:
            grant = json.loads(work.read(_invitation(member), lambda: None) or '{}')
            account['invited'] = bool(grant and grant.get('owner') == owner)
            active = [mid for mid in choices if mid in grant.get('models', [])
                      and grant.get('pins', {}).get(rates.RATES[mid].provider) == pins[rates.RATES[mid].provider]]
            account['active_providers'] = _names(active)
            account['changed'] = active != choices or active != grant.get('models')
            if ledger and account['invited']:
                account['meter'] = ledger.view(member)
    return dict(view, credits=budget.PERSON // rates.CREDIT, providers=_names(choices),
                connected=bool(choices and not view['paused']), offer=_offer_id(pins, choices))


def grant_beta_ai(owner, member, action, offer=None):
    if (not owner or owner != beta_sponsor() or not _identity(member) or member == owner
            or action not in ('grant', 'revoke')):
        raise ValueError('Choose a registered beta tester.')
    with document_store.atomic() as work:
        grant = {}
        if action == 'grant':
            connections = _connections(work, owner)
            choices = _offered(work, owner, connections)
            pins = _pins(connections)
            if not choices or offer != _offer_id(pins, choices):
                raise ValueError('Review the available providers and beta budget before inviting.')
            grant = dict(owner=owner, pins=pins, models=choices, invitation=secrets.token_hex(16))
        work.write(_invitation(member), json.dumps(grant))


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
        self.invitation = None
        self.sponsored_models = {}
        sponsor = beta_sponsor()
        if (sponsor and self.valid and self.member == self.kitchen and sponsor != self.member
                and self.plan == 'beta'):
            grant = self._read(_invitation(self.member))
            # Old single-provider invites never confer broader permissions.
            if (grant.get('owner') == sponsor and grant.get('pins') and grant.get('invitation')
                    and isinstance(grant.get('models'), list)):
                for mid in grant['models']:
                    if rates.available(mid):
                        rate = rates.RATES[mid]
                        alias = INCLUDED_ID if mid == BETA_MODEL else f'{INCLUDED_ID}:{rate.provider}:{mid}'
                        self.sponsored_models[alias] = (mid, rate.provider, rate.label)
                if self.sponsored_models:
                    self.invitation = grant['invitation']
                    self.model = grant['models'][0]
                    self.provider_name = _names(row[0] for row in self.sponsored_models.values())
        self.limit = budget.PERSON // rates.CREDIT if self.invitation else LIMITS.get(self.plan, 0)
        self.available = bool(self.limit and self.provider_name and
                              (self.invitation or os.environ.get('ARBY_INCLUDED_KEY')))
        self.permission = f'users/{self.member}/included_{self.kitchen}.json'

    def ledger(self, month):
        return f'users/{self.kitchen}/ai_usage_{month}.json'

    def _read(self, name):
        raw = document_store.read(name, lambda: None)
        return json.loads(raw) if raw else {}

    def _allowed(self, consent):
        return (self.available and consent.get('model') == self.model
                and consent.get('invitation') == self.invitation)

    def consented(self):
        return self.available and self._allowed(self._read(self.permission))

    def status(self):
        month = period()
        if self.invitation:
            enabled = self.consented()
            try:
                view = budget.Budget(document_store.UnitOfWork(), month).view(self.member)
            except Exception:
                view = dict(limit=self.limit, left=0, used=0, held=0, paused=True, warning=True)
            view['warning'] = enabled and (view['warning'] or view['paused'])
            return dict(view, plan=self.plan, sponsored=True, available=True, enabled=enabled,
                        provider=self.provider_name, display_model=next(iter(self.sponsored_models.values()))[2],
                        model=self.model, continued=True, month=month, invitation=self.invitation)
        bucket = self._read(self.ledger(month)) if self.available else {}
        used = bucket.get('used', 0)
        left = max(0, self.limit - used)
        enabled = self.consented()
        continued = enabled and self._read(self.permission).get('continue') == month
        return dict(plan=self.plan, available=self.available, enabled=enabled, used=used,
                    sponsored=False, display_model=self.model,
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
            if self.invitation:
                record['invitation'] = self.invitation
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
        raw = work.read(name, lambda: None)
        current = DEFAULT.copy() if work.reads[name][0] is None else json.loads(raw or 'null')
        if not isinstance(current, dict) or any(type(current.get(k)) is not int or current[k] < 0 for k in DEFAULT):
            raise ValueError(BETA_UNAVAILABLE)
        key = os.environ.get('ARBY_INCLUDED_KEY')
        if refund:
            current['used'] = max(0, current['used'] - count)
        else:
            consent = json.loads(work.read(self.permission, lambda: None) or '{}')
            if not self._allowed(consent):
                raise ValueError('Review the included provider in Settings → Arby Pro first.')
            left = self.limit - current['used']
            if left < count:
                raise ValueError(f'This needs {count} AI credits and {left} remain. Choose Built-in or use a shorter request.')
            if current['attempts'] >= 2 * self.limit + 5:
                raise ValueError('Many requests have failed this month. Use Built-in or contact support.')
            if current['used'] >= self.limit * .8 and consent.get('continue') != month:
                raise ValueError(f'{left} AI credits left. Confirm continued use in Settings → Arby Pro or choose Built-in.')
            if not key:
                raise ValueError(BETA_UNAVAILABLE)
            current['used'] += count
            current['attempts'] += 1
        work.write(name, json.dumps(current))
        work.commit()
        return key

    def _sponsored_request(self, model_id, instructions, prompt, photo, provider_class):
        choice = self.sponsored_models.get(model_id)
        if not choice or not provider_class:
            raise ValueError(BETA_UNAVAILABLE)
        mid, provider, _ = choice
        amount = rates.reserve(mid, instructions, prompt, photo=photo)
        for _ in range(5):
            try:
                work = document_store.UnitOfWork()
                owner = beta_sponsor()
                grant = json.loads(work.read(_invitation(self.member), lambda: None) or '{}')
                consent = json.loads(work.read(self.permission, lambda: None) or '{}')
                if (not owner or grant.get('owner') != owner or not self._allowed(consent)
                        or grant.get('invitation') != self.invitation or mid not in grant.get('models', [])):
                    raise ValueError(BETA_UNAVAILABLE)
                connections = _connections(work, owner)
                if (not connections.get(provider) or grant['pins'].get(provider) != _pins(connections)[provider]
                        or mid not in _offered(work, owner, connections)):
                    raise ValueError(BETA_UNAVAILABLE)
                # Honoring the owner's pause is independent of personal request counts.
                limits = PersonalLimits(owner)._read(work)
                if not limits['daily'] or not limits['monthly']:
                    raise ValueError(BETA_UNAVAILABLE)
                key = credentials.unlock(connections[provider], owner, provider)
                if not key:
                    raise ValueError(BETA_UNAVAILABLE)
                adapter = provider_class(key)
                adapter.output_limit = rates.MAX_OUTPUT
                month = period()
                ledger = budget.Budget(work, month)
            except Exception:
                raise ValueError(BETA_UNAVAILABLE) from None
            try:
                token = ledger.hold(self.member, mid, amount)
            except document_store.WriteConflict:
                continue
            adapter.usage_callback = partial(budget.reconcile, month, token)
            return mid, adapter
        raise ValueError(BETA_UNAVAILABLE)

    @contextmanager
    def request(self, instructions, prompt, photo=False, *, provider_class=None, model_id=INCLUDED_ID):
        if not self.available:
            raise ValueError('Included AI is unavailable. Use Built-in or connect a personal key.')
        if self.invitation:
            yield self._sponsored_request(model_id, instructions, prompt, photo, provider_class)
            return
        if model_id != INCLUDED_ID:
            raise ValueError(BETA_UNAVAILABLE)
        count = units(instructions, prompt, photo)
        month = period()
        key = self._reserve(month, count)
        try:
            yield (self.model, provider_class(key)) if provider_class else self.model
        except Exception:
            self._reserve(month, count, refund=True)
            raise
