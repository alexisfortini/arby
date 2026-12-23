"""Invite-only beta spending. One atomic ledger per UTC month, independent of kitchen saves."""
import hashlib
import json
import re
import secrets

from app.core import document_store, sponsored_rates as rates

PERSON = 2 * rates.DOLLAR
POOL = 8 * rates.DOLLAR
PROVIDER = {'google': POOL, 'openai': 5 * rates.DOLLAR, 'anthropic': 5 * rates.DOLLAR,
            'xai': 5 * rates.DOLLAR}
UNAVAILABLE = 'Beta AI usage could not be verified. Choose Built-in or try again later.'
FIELDS = ('amount', 'calls', 'input', 'output', 'cached')


def credits(amount):
    # Only presentation uses decimals. Round partial hundredths up for the amount committed.
    return ((amount * 100 + rates.CREDIT - 1) // rates.CREDIT) / 100


def fingerprint(member):
    return hashlib.sha256(member.encode()).hexdigest()


def _valid(owner, model, amount):
    return (isinstance(owner, str) and re.fullmatch('[a-f0-9]{64}', owner)
            and model in rates.RATES and type(amount) is int and amount > 0)


class Budget:
    def __init__(self, work, month):
        self.work = work
        self.name = f'limits/beta_spending_{month}.json'
        raw = work.read(self.name, lambda: None)
        ledger = ({'usage': {}, 'holds': {}, 'paused': False}
                  if work.reads[self.name][0] is None else json.loads(raw))
        if (set(ledger) != {'usage', 'holds', 'paused'} or type(ledger['paused']) is not bool
                or not isinstance(ledger['usage'], dict) or not isinstance(ledger['holds'], dict)):
            raise ValueError(UNAVAILABLE)
        self.data = ledger
        self.holds = ledger['holds']
        self.usage = ledger['usage']
        for owner, rows in self.usage.items():
            for model, totals in rows.items():
                if (set(totals) != set(FIELDS) or not _valid(owner, model, totals['amount'])
                        or any(type(n) is not int or n < 0 for n in totals.values())
                        or not totals['calls'] or totals['cached'] > totals['input']):
                    raise ValueError(UNAVAILABLE)
        for token, row in self.holds.items():
            if (not re.fullmatch('[a-f0-9]{32}', token) or not isinstance(row, list)
                    or len(row) != 3 or not _valid(*row)):
                raise ValueError(UNAVAILABLE)

    def total(self, member=None, provider=None):
        who = fingerprint(member) if member else None

        def matches(owner, model):
            return ((who is None or owner == who)
                    and (provider is None or rates.RATES[model].provider == provider))

        held = sum(amount for owner, model, amount in self.holds.values() if matches(owner, model))
        spent = sum(totals['amount'] for owner, models in self.usage.items()
                    for model, totals in models.items() if matches(owner, model))
        return spent + held, held

    def view(self, member=None):
        limit = PERSON if member else POOL
        total, held = self.total(member)
        by_model = {}
        for owner, rows in self.usage.items():
            if member and owner != fingerprint(member):
                continue
            for model, values in rows.items():
                row = by_model.setdefault(model, dict.fromkeys(FIELDS, 0))
                for key in FIELDS:
                    row[key] += values[key]
        details = [dict(values, label=rates.RATES[model].label, credits=credits(values['amount']))
                   for model, values in by_model.items()]
        return dict(used=credits(total), held=credits(held), limit=limit // rates.CREDIT,
                    left=max(0, round(limit // rates.CREDIT - credits(total), 2)), breakdown=details,
                    warning=total * 5 >= limit * 4, paused=self.data['paused'])

    def save(self):
        self.work.write(self.name, json.dumps(self.data, separators=(',', ':')))
        self.work.commit()

    def hold(self, member, model, amount):
        provider = rates.RATES[model].provider
        if self.data['paused'] or not _valid(fingerprint(member), model, amount):
            raise ValueError(UNAVAILABLE)
        if self.total(member)[0] + amount > PERSON:
            raise ValueError(f'This request needs room for up to {credits(amount):g} credits. '
                             'Try a shorter request, a lighter model or Built-in.')
        if self.total()[0] + amount > POOL or self.total(provider=provider)[0] + amount > PROVIDER[provider]:
            raise ValueError('The shared beta budget cannot cover this request. Choose Built-in.')
        token = secrets.token_hex(16)
        self.holds[token] = [fingerprint(member), model, amount]
        self.save()
        return token


def reconcile(month, token, *, input_tokens, output_tokens, cached_tokens=0):
    """Settle once. On missing counters, disconnection or storage failure leave the hold in place."""
    for _ in range(5):
        try:
            budget = Budget(document_store.UnitOfWork(), month)
            if token not in budget.holds:
                return
            owner, model, reserved = budget.holds.pop(token)
            try:
                amount = rates.cost(model, input_tokens=input_tokens, output_tokens=output_tokens,
                                    cached_tokens=cached_tokens)
            except ValueError:
                budget.holds[token] = [owner, model, reserved]
                budget.data['paused'] = True
                budget.save()
                return
            if not _valid(owner, model, amount):
                return
            if amount > reserved:
                budget.data['paused'] = True
            row = budget.usage.setdefault(owner, {}).setdefault(model, dict.fromkeys(FIELDS, 0))
            for key, value in zip(FIELDS, (amount, 1, input_tokens, output_tokens, cached_tokens)):
                row[key] += value
            budget.save()
            return
        except document_store.WriteConflict:
            continue
        except Exception:
            # A timeout may have committed. Never trigger a second provider call.
            return
