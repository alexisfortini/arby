"""Offline integrity checks for the Arby owner handoff. This does not contact any live service."""
import ast
import base64
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit, unquote

from PIL import Image
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = ROOT / 'docs' / 'launch'
STORE = LAUNCH / 'app-store'
STUDIO = LAUNCH / 'studio'
WEB = ROOT / 'app' / 'web'
failures = []


def verify(condition, detail):
    if not condition:
        failures.append(detail)


def read(path):
    return path.read_text(encoding='utf-8').strip()


def sizes(path, size, opaque=False):
    if not path.is_file():
        failures.append(f'Missing image · {path.relative_to(ROOT)}')
        return
    with Image.open(path) as image:
        verify(image.size == size, f'Unexpected image size · {path.name} · {image.size}')
        verify(not opaque or image.mode == 'RGB', f'Expected opaque RGB · {path.name} · {image.mode}')
        image.verify()


def check_metadata():
    fields = {'name':30, 'subtitle':30, 'promotional_text':170, 'keywords':100, 'description':4000}
    listing = read(STORE / 'listing.md')
    for field, limit in fields.items():
        value = read(STORE / 'metadata' / 'en-US' / (field + '.txt'))
        measured = len(value.encode()) if field == 'keywords' else len(value)
        units = 'UTF-8 bytes' if field == 'keywords' else 'characters'
        verify(0 < measured <= limit, f'{field} exceeds length limit or is missing')
        if field != 'description':
            verify(value in listing and f'{measured} of {limit} {units}' in listing, 'Update listing entry · '+field)
        verify(not re.search(r'TODO|TBD|FIXME|example[.]com|\[insert', value, re.I), 'Placeholder in '+field)
        print(f'{field} · {measured}/{limit} {units}')
    for name in ('ask', 'recipes', 'dish', 'plan', 'cook', 'shop'):
        sizes(STORE / 'web-previews' / (name + '.png'), (1320, 2868), True)
    sizes(ROOT / 'ios/Kitchen/Assets.xcassets/AppIcon.appiconset/RB.png', (1024,1024), True)


def check_guide():
    groups = json.loads(read(STUDIO / 'questions.json'))
    items = [item for group in groups for item in group['items']]
    names = {item[0] for item in items}
    ids = {group['id'] for group in groups}
    screens = {image[0] for group in groups for image in group['images']}
    verify(len(names) == len(items) == 52 and len(ids) == 8, 'Unexpected review count or duplicate question')
    verify(sum(len(item)>4 and item[4]=='launch' for item in items)==12, 'Check launch priorities')
    review = read(LAUNCH / 'decisions.html')
    verify("connect-src 'none'" in review and '<script src=' not in review, 'Review should work offline')
    verify(not re.search(r'__[A-Z]+__', review), 'Unsubstituted token in review')
    verify(read(STUDIO/'studio.js') in review, 'Regenerate decisions.html after changing studio.js')
    payload = re.search(r'<script[^>]+id="dataset"[^>]*>(.*?)</script>',review,re.S)
    if not payload:
        failures.append('Review data not embedded')
    else:
        data = json.loads(payload[1])
        verify(data['groups']==groups, 'Update embedded review questions')
        for name in screens:
            path = STUDIO / 'previews' / (name+'.webp')
            sizes(path,(440,956))
            verify(base64.b64decode(data['images'][name].split(',',1)[1]) == path.read_bytes(),
                   'Update embedded screenshot · '+name)
    print(f'Workbook · {len(items)} questions · {len(screens)} screenshots · {len(groups)} topics')
    return ids


def check_portal(topics):
    page = read(LAUNCH/'index.html')
    doc = BeautifulSoup(page, 'html.parser')
    url = doc.find(id='openBeta')['href']
    result = subprocess.run([sys.executable, '-X','utf8',str(ROOT/'tools'/'build-owner.py'),url,'--check'],
                            capture_output=True, text=True, encoding='utf-8')
    verify(result.returncode==0, 'Rebuild the launch kit before packaging. '+result.stderr[-240:])
    qr_path = LAUNCH/'phone-test.png'
    with Image.open(qr_path) as qr:
        verify(qr.width == qr.height and qr.width >= 360, 'Check QR code dimensions')
        qr.verify()
    verify("connect-src 'none'" in page and not doc.select('script[src], link[rel=stylesheet]'),
           'Launch kit must work offline')
    verify(not re.search(r'__[A-Z]+__',page), 'Unsubstituted token in launch kit')
    verify(read(STUDIO/'owner.js') in page, 'Regenerate index.html after changing owner.js')
    code = read(STUDIO/'observations.js').replace('__MODEL_FIELDS__',read(LAUNCH/'provider-benchmark.csv')).replace('__SESSION_FIELDS__',read(LAUNCH/'beta-scorecard.csv'))
    verify(code in page and doc.find(id='labForm'), 'Check test log template or export headers')
    verify(len(doc.select('[data-page]')) == 12, 'Check launch sections')
    verify(len(doc.select('input[data-task]')) == 19, 'Check launch tasks')
    verify(len(doc.select('.field-copies section')) == 5, 'Check store copy areas')
    for file in (STORE/'metadata'/'en-US').glob('*.txt'):
        verify(doc.find(id='copy-'+file.stem).get_text().strip() == read(file), 'Outdated listing · '+file.name)
    ids = [t['id'] for t in doc.select('[id]')]
    verify(len(set(ids)) == len(ids), 'Duplicate IDs in launch kit')
    pictures = json.loads(doc.find(id='pictures').string)
    for name, (_, uri) in pictures.items():
        source = qr_path if name == 'qr' else STUDIO/'previews'/(name+'.webp')
        verify(base64.b64decode(uri.split(',',1)[1]) == source.read_bytes(), 'Outdated launch image · '+name)
    for link in doc.select('a[href]'):
        href = link['href']
        if link.has_attr('data-screen'):
            verify(link['data-screen'] in pictures, 'Invalid screen link')
        elif href.startswith('#'):
            verify(href[1:] in ids, 'Invalid launch destination · '+href)
        elif href.startswith('decisions.html'):
            fragment = urlsplit(href).fragment
            verify(not fragment or fragment in topics, 'Invalid review link · '+fragment)
        else:
            verify(href.startswith(('https://','http://localhost:', 'http://127.0.0.1:', 'data:')), 'Invalid launch link')
    for button in doc.select('button[data-path]'):
        file = (ROOT / button['data-path']).resolve()
        verify(file.is_relative_to(ROOT) and file.exists(), 'Missing source file · '+button['data-path'])
    print('Owner kit · 12 sections · 19 checklist items · 5 store fields · verified source links and embedded images')


def check_links(topics):
    count = 0
    docs = [ROOT/'README.md', ROOT/'DEVELOPMENT.md', ROOT/'docs/API_KEYS.md', ROOT/'ios/README.md',
            *LAUNCH.rglob('*.md')]
    home = BeautifulSoup(read(docs[0]), 'html.parser')
    for item in home.select('img[src],a[href]'):
        link = item.get('src') or item['href']
        if not urlsplit(link).scheme:
            verify((ROOT/unquote(urlsplit(link).path)).is_file(), 'Missing README destination · '+link)
        if item.name == 'img':
            verify(item.get('alt'), 'Add README alternative text · '+link)
    sections = {re.sub(r' +', '-', name.lower()) for name in
                re.findall(r'^#{2,3} (.+)$', read(docs[2]), re.M)}
    for doc in docs:
        for line, value in enumerate(read(doc).splitlines(),1):
            for url in re.findall(r'\[[^]]+\]\(([^)]+)\)',value):
                parts = urlsplit(url)
                if parts.scheme or parts.netloc:
                    continue
                target = (doc.parent / unquote(parts.path)).resolve() if parts.path else doc
                label = f'{doc.relative_to(ROOT)}:{line} · {url}'
                verify(target.is_relative_to(ROOT) and target.exists(), 'Unresolved link · '+label)
                if target.name=='decisions.html' and parts.fragment:
                    verify(parts.fragment in topics, 'Unresolved topic · '+label)
                if target == docs[2] and parts.fragment:
                    verify(parts.fragment in sections, 'Unresolved API guide section · '+label)
                count += 1
    print(f'Local links · {count} across {len(docs)} documents')


def check_runtime():
    package = json.loads(read(ROOT/'package.json'))
    version = package['version']
    verify("VERSION = '"+version+"'" in read(WEB/'server.py'), 'Server version mismatch')
    verify("$Version = '"+version+"'" in read(ROOT/'deploy.ps1'), 'Deploy version mismatch')
    verify(json.loads(read(ROOT/'package-lock.json'))['version']==version, 'Node lock version mismatch')
    static = WEB/'static'
    for item in json.loads(read(static/'manifest.json'))['icons']:
        sizes(WEB/item['src'].lstrip('/'),tuple(map(int,item['sizes'].split('x'))))
    module = ast.parse(read(ROOT/'app/core/inspiration.py'))
    keys = [ast.literal_eval(node.args[0]) for node in ast.walk(module) if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name) and node.func.id=='_dish']
    verify(len(set(keys)) == len(keys) == 26, 'Check built-in recipe IDs or counts')
    verify('/static/food/' not in read(ROOT/'app/core/inspiration.py'), 'Remove generated recipe art')
    vendor = WEB / 'static' / 'vendor' / 'print'
    worker_files = ['reader.mjs','worker.min.js','core.wasm.js','eng.traineddata.gz']
    size = sum((vendor / file).stat().st_size for file in worker_files)
    verify(6_000_000 < size < 7_500_000, 'Check browser reader build or update its download note')
    verify((vendor / 'credits.txt').is_file(), 'Missing print reader credits')
    print(f'Print reader · {size:,} bytes on demand')
    print(f'Runtime · v{version} · {len(keys)} recipes · attached recipe photos only')


if __name__ == '__main__':
    owner = (LAUNCH/'index.html').is_file()
    topics = set()
    if owner:
        check_metadata()
        topics = check_guide()
    check_links(topics)
    if owner:
        check_portal(topics)
    check_runtime()
    if failures:
        print('\n'.join(failures),file=sys.stderr)
        raise SystemExit(1)
    print('Launch files checked. Owner approval, device testing and external accounts remain separate.')
