"""Deterministic ingredient arithmetic and bounded public recipe imports."""
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
from fractions import Fraction
from urllib.parse import urlsplit, urljoin

UNICODE_FRACTIONS = dict(zip('¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞', ['1/4','1/2','3/4','1/7','1/9','1/10','1/3','2/3','1/5','2/5','3/5','4/5','1/6','5/6','1/8','3/8','5/8','7/8']))
NUMBER = r'(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+)'
QUANTITY = re.compile(r'^\s*(' + NUMBER + r')(?:\s*[-–]\s*(' + NUMBER + r'))?(?=\s|[a-zA-Z(]|$)(.*)$')
UNITS = {
    'g': ('mass', 1), 'gram': ('mass',1), 'grams': ('mass',1), 'kg': ('mass',1000), 'kilogram': ('mass',1000), 'kilograms': ('mass',1000),
    'oz': ('mass',28.349523125), 'ounce': ('mass',28.349523125), 'ounces': ('mass',28.349523125), 'lb': ('mass',453.59237), 'lbs': ('mass',453.59237), 'pound': ('mass',453.59237), 'pounds': ('mass',453.59237),
    'ml': ('volume',1), 'milliliter': ('volume',1), 'milliliters': ('volume',1), 'l': ('volume',1000), 'liter': ('volume',1000), 'liters': ('volume',1000),
    'tsp': ('volume',4.92892159375), 'teaspoon': ('volume',4.92892159375), 'teaspoons': ('volume',4.92892159375),
    'tbsp': ('volume',14.78676478125), 'tablespoon': ('volume',14.78676478125), 'tablespoons': ('volume',14.78676478125),
    'cup': ('volume',236.5882365), 'cups': ('volume',236.5882365), 'fl oz': ('volume',29.5735295625),
}

def number(text):
    return sum((Fraction(part) for part in text.split()), Fraction())

def format_number(value):
    if value.denominator == 1:
        return str(value.numerator)
    if value.denominator in (2,3,4,5,6,8,10,12,16):
        whole, remainder = divmod(value.numerator, value.denominator)
        return (str(whole) + ' ' if whole else '') + str(Fraction(remainder, value.denominator))
    return f'{float(value):.3f}'.rstrip('0').rstrip('.')

def scale_ingredients(lines, old_servings, new_servings, system='original'):
    try:
        old, new = Fraction(str(old_servings)), Fraction(str(new_servings))
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ValueError('Use a numeric serving size, such as 2 or 1/2.')
    if not Fraction(1,4) <= old <= 1000 or not Fraction(1,4) <= new <= 1000:
        raise ValueError('Servings must be between 0.25 and 1,000.')
    if system not in ('original', 'metric', 'us') or not isinstance(lines, list) or len(lines) > 500:
        raise ValueError('Choose valid units and up to 500 ingredient lines.')
    output, warnings = [], []
    for raw in lines:
        if not isinstance(raw, str) or len(raw) > 2000:
            raise ValueError('Each ingredient must be text under 2,000 characters.')
        normalized = raw
        for symbol, fraction in UNICODE_FRACTIONS.items():
            normalized = re.sub(r'(\d)' + symbol, r'\1 ' + fraction, normalized).replace(symbol, fraction)
        match = QUANTITY.match(normalized)
        if not match:
            output.append(raw)
            if raw.strip(): warnings.append(raw)
            continue
        try:
            quantities = [number(match[1]) * new / old]
            if match[2]: quantities.append(number(match[2]) * new / old)
            if max(quantities) > 10**12:
                raise ValueError
        except (ValueError, ZeroDivisionError, OverflowError):
            output.append(raw)
            warnings.append(raw)
            continue
        rest = match[3]
        unit_match = re.match(r'\s*(fl oz|[a-zA-Z]+)\.?\b(.*)', rest)
        if system != 'original' and unit_match and unit_match[1].lower() in UNITS:
            kind, multiplier = UNITS[unit_match[1].lower()]
            base = [q * Fraction(str(multiplier)) for q in quantities]
            if system == 'metric':
                target = ('kg' if max(base) >= 1000 else 'g') if kind == 'mass' else ('l' if max(base) >= 1000 else 'ml')
            else:
                target = ('lb' if max(base) >= 453.59237 else 'oz') if kind == 'mass' else ('cups' if max(base) >= 59 else 'tbsp' if max(base) >= 14 else 'tsp')
            quantities = [q / Fraction(str(UNITS[target][1])) for q in base]
            rest = ' ' + target + unit_match[2]
        output.append('–'.join(format_number(q) for q in quantities) + (' ' if rest and not rest[0].isspace() else '') + rest)
    return {'ingredients': output, 'servings': float(new), 'unchanged': warnings,
            'notice': 'Review quantities and cooking times. Unit conversion uses US measures and keeps volume and weight separate.'}

def fetch_public_page(url):
    """Pin a validated public IP for every connection, including redirects."""
    for _ in range(4):
        parsed = urlsplit(url)
        if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None,80,443):
            raise ValueError('Enter a public HTTP or HTTPS recipe link without login details.')
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80), type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
            raise ValueError('Only public recipe websites can be imported.')
        ip = addresses[0][4][0]
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        connection = http.client.HTTPSConnection(parsed.hostname, port, timeout=15) if parsed.scheme == 'https' else http.client.HTTPConnection(parsed.hostname, port, timeout=15)
        sock = socket.create_connection((ip, port), timeout=15)
        try:
            connection.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parsed.hostname) if parsed.scheme == 'https' else sock
            connection.request('GET', (parsed.path or '/') + ('?' + parsed.query if parsed.query else ''), headers={'User-Agent':'ArbyRecipeImporter/1.0', 'Accept':'text/html,application/ld+json', 'Accept-Encoding':'identity'})
            response = connection.getresponse()
            if response.status in (301,302,303,307,308):
                url = urljoin(url, response.getheader('Location', ''))
                continue
            if response.status != 200:
                raise ValueError('This website did not allow import. Paste the recipe text or import a photo instead.')
            content = response.read(2 * 1024 * 1024 + 1)
            if len(content) > 2 * 1024 * 1024:
                raise ValueError('This page is too large. Paste the recipe text instead.')
            return content.decode('utf-8', errors='replace'), url
        finally:
            connection.close()
            sock.close()
    raise ValueError('This link redirects too many times. Use the final recipe URL.')

def structured_recipe(value, source_url=None):
    """Read common JSON-LD Recipe formats and kitchen exports without executing markup."""
    from bs4 import BeautifulSoup

    def recipes(data, depth=0):
        if depth > 20:
            return
        if isinstance(data, list):
            for child in data:
                yield from recipes(child, depth + 1)
        elif isinstance(data, dict):
            kinds = data.get('@type', [])
            if not isinstance(kinds, list):
                kinds = [kinds]
            if (any(str(kind).rstrip('/').split('/')[-1].casefold() == 'recipe' for kind in kinds)
                    or (not source_url and data.get('name') and ('ingredients' in data or 'recipeIngredient' in data))):
                yield data
            for child in data.values():
                if isinstance(child, (list, dict)):
                    yield from recipes(child, depth + 1)

    def text(s):
        if not isinstance(s, str):
            return ''
        return html.unescape(BeautifulSoup(s, 'html.parser').get_text(' ', strip=True) if '<' in s else s)

    def lines(data, depth=0):
        if depth > 16:
            return []
        if isinstance(data, list):
            return [s for child in data for s in lines(child, depth + 1)]
        if isinstance(data, dict):
            return lines(data.get('itemListElement') or data.get('text') or data.get('name'), depth + 1)
        if isinstance(data, str):
            return [line for line in map(text, data.splitlines()) if line.strip()]
        return []

    def minutes(value):
        match = re.fullmatch(r'PT(?:(\d{1,4})H)?(?:(\d{1,4})M)?(?:\d+S)?', str(value), re.I)
        if match:
            duration = int(match[1] or 0) * 60 + int(match[2] or 0)
        else:
            simple = re.fullmatch(r'(\d{1,5})(?:\s*min(?:ute)?s?)?', str(value), re.I)
            duration = int(simple[1]) if simple else 0
        return duration if duration <= 10080 else 0

    for item in recipes(value):
        name = text(item.get('name')).strip()
        if not name:
            continue
        servings = re.search(r'\d+(?:\.\d+)?', str(item.get('recipeYield', item.get('servings', ''))))
        result = {
            'id':'draft', 'name':name[:200], 'source':'user',
            'ingredients':lines(item.get('recipeIngredient') or item.get('ingredients')),
            'instructions':lines(item.get('recipeInstructions') or item.get('instructions')),
            'prep_minutes':minutes(item.get('prepTime') or item.get('prep_minutes')),
            'cook_minutes':minutes(item.get('cookTime') or item.get('cook_minutes')),
            'notes':text(item.get('notes'))[:20000],
        }
        if servings and 0 < float(servings[0]) <= 1000:
            result['servings'] = float(servings[0])
        link = source_url or item.get('source_url') or item.get('url')
        if isinstance(link, str) and link.startswith(('https://', 'http://')):
            result['source_url'] = link
        category = lines(item.get('recipeCategory') or item.get('category'))
        if category:
            result['category'] = category[0][:120]
        if item.get('tags'):
            result['tags'] = lines(item['tags'])[:100]
        return result
    return None


def import_link(url):
    from bs4 import BeautifulSoup
    content, final_url = fetch_public_page(url)
    soup = BeautifulSoup(content, 'html.parser')
    for script in soup.find_all('script', type='application/ld+json'):
        try:
            result = structured_recipe(json.loads(script.string or script.get_text()), final_url)
        except (ValueError, RecursionError):
            continue
        if result:
            return result
    raise ValueError('No structured recipe was found. Paste the recipe text or import a photo instead.')
