"""Explicit, user-initiated catalog search and shopping handoffs."""
import hashlib
import http.client
import json
import os
import re
import time
from urllib.parse import urlencode, urlsplit, quote

from flask import Blueprint, g, jsonify, request
from flask_login import login_required, current_user

from app.core.capture import pantry_item
from app.core.storage import read_json, write_json, file_lock
from app.web.kitchen import _shopping


def catalog_key():
    key = os.getenv('THEMEALDB_API_KEY', '').strip()
    development = not os.getenv('K_SERVICE') and os.getenv('ARBY_ENV') == 'development'
    if development and key in ('', '1'):
        return '1'
    return key if re.fullmatch('[a-zA-Z0-9_-]+', key) and key != '1' else None


def search_enabled():
    return bool(catalog_key())


def can_search_mealdb():
    # Only the public developer key is allowed for a guest on a local server.
    key = catalog_key()
    return bool(key and (key == '1' or (current_user.is_authenticated and not g.get('trial'))))


def instacart_enabled():
    return bool(os.getenv('INSTACART_API_KEY', '').strip()) and (
        os.getenv('INSTACART_ENV') == 'production' or
        (not os.getenv('K_SERVICE') and os.getenv('INSTACART_ENV') == 'development'))


def spoonacular_enabled():
    return (bool(os.environ.get('SPOONACULAR_API_KEY','').strip()) and
            os.environ.get('SPOONACULAR_APPROVED','').casefold() == 'true')


def charge_request(agent, service):
    # Optional daily account budgets for paid external calls. No search terms or items.
    from datetime import datetime, timezone
    try:
        limit = int(os.environ.get('ARBY_CONNECTOR_DAILY_LIMIT') or 25)
    except ValueError:
        raise ValueError('Check the daily connector limit in server settings.') from None
    if limit <= 0:
        return
    key = datetime.now(timezone.utc).date().isoformat()
    path = os.path.join(agent.personal_state_dir,'connector_calls.json')
    with file_lock(path):
        usage = read_json(path,{})
        if usage.get('day') != key:
            usage = {'day':key}
        if usage.get(service,0) >= limit:
            raise ValueError('This service reached its daily budget. Use copy and paste or try again tomorrow.')
        usage[service] = usage.get(service,0)+1
        write_json(path,usage)


def _request(host, path, payload=None, secret=None, *, api_key=None):
    connection = http.client.HTTPSConnection(host, timeout=10)
    try:
        headers = {'Accept': 'application/json', 'User-Agent': 'RBKitchen/2.0'}
        if api_key:
            headers['x-api-key'] = api_key
        if secret:
            headers['Authorization'] = 'Bearer ' + secret
        if payload:
            headers['Content-Type'] = 'application/json'
        connection.request('POST' if payload else 'GET', path,
                           json.dumps(payload).encode() if payload else None, headers)
        response = connection.getresponse()
        if response.status == 429:
            raise ValueError('This service is busy. Try again later.')
        if response.status not in (200, 201):
            raise ValueError('This connection is unavailable. Try again later.')
        raw=response.read(3_000_001)
        if len(raw)>3_000_000:
            raise ValueError('The provider sent too many results. Try a more specific search.')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('The service could not provide a result.')
        return data
    except (OSError, json.JSONDecodeError, http.client.HTTPException, UnicodeError, RecursionError):
        raise ValueError('Could not reach this service. Check the connection and try again.') from None
    finally:
        connection.close()


def recipe_query(query):
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100:
        raise ValueError('Enter a recipe name between 2 and 100 characters.')
    return query.strip()


def search_sources(query):
    """Display live attribution links only. Never persist or send API content to an AI."""
    if not spoonacular_enabled():
        raise ValueError('This recipe catalog is unavailable.')
    args=urlencode({'query':recipe_query(query),'addRecipeInformation':'true','number':10})
    result=_request('api.spoonacular.com','/recipes/complexSearch?'+args,
                    api_key=os.environ['SPOONACULAR_API_KEY'].strip())
    rows=[]
    results = result.get('results')
    for hit in results[:10] if isinstance(results, list) else []:
        if not isinstance(hit,dict):
            continue
        title, source, link = [hit.get(k) for k in ('title','sourceName','sourceUrl')]
        if not all(isinstance(s,str) and s.strip() for s in (title,source,link)):
            continue
        try:
            target=urlsplit(link)
            if (target.scheme not in ('http','https') or not target.hostname or target.username or
                    target.password or target.port not in (None,80,443) or '\\' in link):
                continue
        except ValueError:
            continue
        rows.append({'name':title[:200],'attribution':source[:150],'source_url':link,'link_only':True})
    return rows


def search_recipes(query):
    key = catalog_key()
    if not key:
        raise ValueError('Catalog search is unavailable. Paste a recipe or a public recipe link.')
    query=recipe_query(query)
    result = _request('www.themealdb.com', f'/api/json/v1/{key}/search.php?' + urlencode({'s': query.strip()}))
    rows = []
    meals = result.get('meals')
    for meal in meals[:16] if isinstance(meals, list) else []:
        if not isinstance(meal, dict) or not meal.get('strMeal') or not str(meal.get('idMeal', '')).isdigit():
            continue
        if any(value is not None and not isinstance(value, str)
               for field, value in meal.items() if field.startswith('str')):
            continue
        name = meal['strMeal'].strip()[:200]
        if not name:
            continue
        image = meal.get('strMealThumb') or ''
        if not image.startswith(('https://www.themealdb.com/images/', 'https://themealdb.com/images/')):
            image = None
        source = 'https://www.themealdb.com/meal/' + str(meal['idMeal']) + '-' + quote(name.replace(' ', '-'))
        items = []
        for i in range(1, 21):
            food = (meal.get(f'strIngredient{i}') or '').strip()
            amount = (meal.get(f'strMeasure{i}') or '').strip()
            if food:
                items.append((amount + ' ' + food).strip())
        steps = [s.strip() for s in (meal.get('strInstructions') or '').splitlines() if s.strip()]
        rows.append({'name': name, 'image_url': image, 'ingredients': items, 'instructions': steps,
                     'source': 'TheMealDB', 'category': meal.get('strCategory') or 'Uncategorized',
                     'source_url': source, 'notes': 'Recipe and image from TheMealDB\n' + source})
    return rows


def line_item(raw):
    # Keep the original text visible and only attach supported, unambiguous units.
    line = raw.strip()
    if not line or len(line) > 500:
        raise ValueError('Check the item names before sharing.')
    result = {'name': line, 'display_text': line}
    try:
        part = pantry_item(line)
    except ValueError:
        return result
    if part['item'] != line:
        result['name'] = part['item'].split(',')[0].strip() or line
        units = {'ct': 'each', 'cup': 'cup', 'cups': 'cup', 'g': 'gram', 'kg': 'kilogram',
                 'lb': 'pound', 'lbs': 'pound', 'oz': 'ounce', 'ml': 'milliliter', 'l': 'liter',
                 'tbsp': 'tablespoon', 'tsp': 'teaspoon'}
        unit = units.get(part['unit'])
        if unit and 0 < part['quantity'] <= 10000:
            result['line_item_measurements'] = [{'unit': unit, 'quantity': part['quantity']}]
    return result


def instacart_link(agent, ids):
    if not instacart_enabled() or g.get('trial'):
        raise ValueError('Use Copy list to shop, or sign in to a connected kitchen.')
    if not isinstance(ids, list) or not 1 <= len(ids) <= 200 or any(not isinstance(i, str) for i in ids):
        raise ValueError('Select 1–200 items to share with Instacart.')
    requested = set(ids)
    items = [line_item(r['name']) for r in _shopping(agent, None) if r['id'] in requested and not r['checked']]
    if len(items) != len(requested):
        raise ValueError('Your list has changed. Reload it before sharing.')
    production = os.getenv('INSTACART_ENV') == 'production'
    host = 'connect.instacart.com' if production else 'connect.dev.instacart.tools'
    payload = {'title': 'Arby shopping list', 'link_type': 'shopping_list', 'expires_in': 7, 'line_items': items}
    fingerprint = hashlib.sha256((host + json.dumps(payload, sort_keys=True)).encode()).hexdigest()
    cache_path = os.path.join(agent.personal_state_dir, 'instacart_' + os.path.basename(agent.user_state_dir) + '.json')
    cached = read_json(cache_path, {})
    if cached.get('hash') == fingerprint and cached.get('until', 0) > time.time():
        return cached['url']
    charge_request(agent,'instacart')
    result = _request(host, '/idp/v1/products/products_link', payload, os.environ['INSTACART_API_KEY'].strip())
    url = result.get('products_link_url') or ''
    if not isinstance(url,str) or '\\' in url:
        raise ValueError('Invalid shopping link. Copy the list to continue.')
    try:
        target = urlsplit(url)
        port = target.port
    except ValueError:
        raise ValueError('Invalid shopping link. Copy the list to continue.') from None
    allowed = ('instacart.com', 'instacart.ca') if production else ('instacart.tools', 'instacart.com', 'instacart.ca')
    if (target.scheme != 'https' or target.username or target.password or port not in (None, 443)
            or not any(target.hostname == name or (target.hostname or '').endswith('.' + name) for name in allowed)):
        raise ValueError('Instacart did not return a valid link. Copy your list to continue.')
    write_json(cache_path, {'hash': fingerprint, 'until': time.time() + 6 * 86400, 'url': url})
    return url


def register_connectors(app, get_agent):
    bp = Blueprint('connectors', __name__)

    @app.context_processor
    def connection_status():
        spoon = spoonacular_enabled() and current_user.is_authenticated and not g.get('trial')
        return {'has_recipe_search': can_search_mealdb() or spoon, 'has_mealdb': can_search_mealdb(),
                'has_spoonacular': spoon, 'has_instacart': instacart_enabled() and not g.get('trial') and g.get('kitchen_role') != 'viewer'}

    @bp.post('/api/connectors/recipes')
    @login_required
    def recipe_search():
        data = request.get_json() or {}
        query = recipe_query(data.get('query'))
        provider = data.get('provider') or 'themealdb'
        if provider=='spoonacular' and spoonacular_enabled() and not g.get('trial'):
            charge_request(get_agent(),provider)
            return jsonify(recipes=search_sources(query))
        if provider=='themealdb' and can_search_mealdb():
            if not g.get('trial'):
                charge_request(get_agent(),provider)
            return jsonify(recipes=search_recipes(query))
        raise ValueError('Choose an available recipe source.')

    @bp.post('/api/connectors/instacart')
    @login_required
    def instacart():
        return jsonify(url=instacart_link(get_agent(), (request.get_json() or {}).get('ids')))

    app.register_blueprint(bp)
