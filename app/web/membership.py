"""No payments. Compare previews and manage opt-in, invite-only AI tests."""
import time
from flask import Blueprint, flash, jsonify, redirect, render_template, request
from flask_login import login_required
from app.core.allowance import LIMITS
from app.core.schemas import MealDetail


PERSONAL_PROVIDERS = {'google': 'Google', 'openai': 'OpenAI', 'anthropic': 'Anthropic', 'xai': 'xAI'}


def _compare_options(manager):
    models = manager.get_available_models()
    for name, label in PERSONAL_PROVIDERS.items():
        available = [m for m in models if m['provider'] == name and not m['locked'] and not m.get('included')]
        yield {'label': label, 'name': name, 'models': available, 'connected': name in manager.providers}


def _check_choices(options, choices):
    if not isinstance(choices, list) or not 1 <= len(choices) <= len(options):
        raise ValueError('Choose one model per provider.')
    seen = set()
    for choice in choices:
        if not isinstance(choice, dict) or not any(
            m['id'] == choice.get('model') for option in options
            if option['name'] == choice.get('provider') for m in option['models']
        ):
            raise ValueError('Reconnect this provider or choose an available model.')
        if choice['provider'] in seen:
            raise ValueError('Choose one model per provider.')
        seen.add(choice['provider'])


def register_membership(app, get_agent):
    bp = Blueprint('membership', __name__)

    @app.context_processor
    def usage_warning():
        from flask_login import current_user
        if not current_user.is_authenticated or request.path == '/settings/pro':
            return {}
        manager = get_agent().model_manager
        pool = manager.allowance
        if pool.available and not manager.personal_override:
            meter = pool.status()
            if meter['sponsored'] and not meter['enabled']:
                return dict(beta_invite=meter)
            if meter['warning']:
                return dict(usage_notice=meter)
        return {}

    @bp.route('/settings/pro', methods=['GET', 'POST'])
    @login_required
    def membership():
        manager = get_agent().model_manager
        pool = manager.allowance
        if request.method == 'POST':
            action = request.form.get('action')
            if manager.personal_override and action != 'pause':
                raise ValueError('Your personal key already covers this provider.')
            if action == 'enable' and request.form.get('permission') != 'yes':
                raise ValueError('Review the provider and confirm before enabling included AI.')
            if pool.invitation and action != 'pause' and request.form.get('invitation') != pool.invitation:
                raise ValueError('This invitation changed. Review the available providers again.')
            pool.choose(action, request.form.get('model'))
            flash('AI choice saved for this kitchen.', 'success')
            return redirect('/settings/pro')
        return render_template('membership.html', meter=pool.status(), limits=LIMITS,
                               personal_override=manager.personal_override,
                               keys=any(manager.providers))

    @bp.route('/settings/compare', methods=['GET', 'POST'])
    @login_required
    def compare():
        manager = get_agent().model_manager
        limits = manager.personal_limits
        if request.method == 'GET' and request.args.get('usage') == '1':
            return jsonify(status='ok', left=limits.status()['left'])
        options = list(_compare_options(manager))
        if request.method == 'GET':
            return render_template('compare.html', options=options, left=limits.status()['left'],
                                   connected=sum(bool(o['models']) for o in options))
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('permission') is not True:
            raise ValueError('Review the selected providers before sending a request.')
        if 'review' in data:
            # Check the whole selection before any parallel calls. Each actual
            # generation still debits atomically, including across tabs.
            _check_choices(options, data['review'])
            limits.check(count=len(data['review']))
            return jsonify(status='ok')
        _check_choices(options, [data])
        model_id = data['model']
        prompt = data.get('prompt')
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 4000:
            raise ValueError('Type a recipe request of up to 4,000 characters.')
        start = time.monotonic()
        result = manager.generate(model_id,
            'Write one useful recipe from the request. Keep the ingredients and directions concise. '
            'Use one line per ingredient or instruction. Do not invent stored preferences or use external tools.',
            prompt.strip(), schema=MealDetail)
        meal = MealDetail.model_validate(result)
        return jsonify(status='ok', seconds=round(time.monotonic()-start, 1), title=meal.name,
                       servings=meal.servings, ingredients=meal.ingredients, steps=meal.instructions)

    app.register_blueprint(bp)
