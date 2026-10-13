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
    old, new = Fraction(str(old_servings)), Fraction(str(new_servings))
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
        quantities = [number(match[1]) * new / old]
        if match[2]: quantities.append(number(match[2]) * new / old)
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
            'notice': 'Review quantities and cooking times. Unit conversion uses US measures; volume is never converted to weight.'}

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

def import_link(url):
    from bs4 import BeautifulSoup
    content, final_url = fetch_public_page(url)
    soup = BeautifulSoup(content, 'html.parser')
    def recipes(value):
        if isinstance(value, list):
            for child in value: yield from recipes(child)
        elif isinstance(value, dict):
            types = value.get('@type', [])
            if 'Recipe' in (types if isinstance(types, list) else [types]): yield value
            for child in value.values():
                if isinstance(child, (list,dict)): yield from recipes(child)
    def steps(value):
        if isinstance(value, str): return [html.unescape(BeautifulSoup(value, 'html.parser').get_text(' ', strip=True))]
        if isinstance(value, list): return [s for item in value for s in steps(item)]
        if isinstance(value, dict): return steps(value.get('itemListElement') or value.get('text') or [])
        return []
    for script in soup.find_all('script', type='application/ld+json'):
        try: candidates = list(recipes(json.loads(script.string or script.get_text())))
        except (ValueError, RecursionError): continue
        for item in candidates:
            if not item.get('name'): continue
            servings = re.search(r'\d+(?:\.\d+)?', str(item.get('recipeYield', '2')))
            def minutes(key):
                duration = re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?', str(item.get(key, '')))
                return int(duration[1] or 0)*60 + int(duration[2] or 0) if duration else 0
            ingredients = item.get('recipeIngredient', [])
            if not isinstance(ingredients, list): ingredients = [ingredients]
            return {'id':'draft', 'name':html.unescape(str(item['name']))[:200], 'ingredients':[html.unescape(str(x)) for x in ingredients],
                    'instructions':steps(item.get('recipeInstructions', [])), 'servings':float(servings[0]) if servings else 2,
                    'prep_minutes':minutes('prepTime'), 'cook_minutes':minutes('cookTime'), 'source':'user',
                    'notes':'Imported from ' + final_url + '\nReview the yield, ingredients, and instructions before saving.'}
    raise ValueError('No structured recipe was found. Paste the recipe text or import a photo instead.')
