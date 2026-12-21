"""Small authenticated contract for an explicitly saved, offline grocery checklist."""
import os
import re
from flask import abort, g, jsonify, request
from flask_login import current_user, login_required


def phone_scope():
    from app.web.kitchen import digest
    if not current_user.is_authenticated:
        return ''
    return digest(['rb-grocery-scope-v1', current_user.id, g.get('kitchen_owner', current_user.id)])


def offline_row(item):
    from app.web.kitchen import digest
    # Checking the same item twice is harmless. A renamed item must be reviewed.
    return {'id': item['id'], 'name': item['name'], 'checked': bool(item.get('checked')),
            'version': digest([item['id'], item['name']])}


def update_checks(agent, changes, items):
    from app.web.server import get_progress, set_progress
    if not isinstance(changes, dict) or not changes or any(type(v) is not bool for v in changes.values()):
        raise ValueError('Select groceries to update.')
    valid = {item['id'] for item in items}
    if not valid.issuperset(changes):
        raise ValueError('Your list changed. Reload it before checking off items.')
    updated = set(get_progress('checked_groceries')) & valid
    for identity, checked in changes.items():
        if checked:
            updated.add(identity)
        else:
            updated.discard(identity)
    set_progress('checked_groceries', sorted(updated))
    custom = agent.load_custom_groceries()
    if any(r['id'] in changes for r in custom):
        for row in custom:
            if row['id'] in changes:
                row['checked'] = changes[row['id']]
        agent.save_custom_groceries(custom)


def install_phone(bp, get_agent):
    from app.web.kitchen import _shopping

    @bp.get('/.well-known/apple-app-site-association')
    def apple_domain():
        # Dormant until the owner registers a bundle ID and enables the capability.
        identity = os.getenv('ARBY_APPLE_APP_ID', '').strip()
        if not re.fullmatch(r'[A-Z0-9]{10}\.[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+', identity):
            abort(404)
        return jsonify(webcredentials={'apps': [identity]})

    @bp.app_context_processor
    def scope_value():
        return {'phone_scope': phone_scope()}

    @bp.route('/api/kitchen/offline', methods=['GET', 'POST'])
    @login_required
    def offline():
        agent = get_agent()
        scope = phone_scope()
        period = request.args.get('days', '14')
        periods = {'all': None, 'custom': -1, '0': 0, '2': 2, '6': 6, '14': 13}
        if period not in periods:
            raise ValueError('Choose a shopping period.')
        if request.method == 'POST':
            data = request.get_json() or {}
            if scope != data.get('scope'):
                raise ValueError('This list belongs to a different kitchen. Switch back before syncing.')
            edits = data.get('changes')
            if not isinstance(edits, list) or not edits:
                raise ValueError('Select the checkmarks to sync.')
            active = _shopping(agent, None)
            versions = {item['id']: offline_row(item)['version'] for item in active}
            changes = {}
            for change in edits:
                if (not isinstance(change, dict) or not isinstance(change.get('id'), str)
                        or change['id'] in changes or type(change.get('checked')) is not bool):
                    raise ValueError('Check the items on your offline list.')
                if change['id'] not in versions or versions[change['id']] != change.get('version'):
                    return jsonify(status='error', message='A grocery changed or was removed. Review the current list before syncing.'), 409
                changes[change['id']] = change['checked']
            update_checks(agent, changes, active)
        rows = _shopping(agent, periods[period])
        return jsonify(scope=scope, period=period, items=[offline_row(r) for r in rows],
                       editable=g.get('kitchen_role') != 'viewer')
