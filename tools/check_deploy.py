"""Local deployment checks for deploy.ps1 and deploy.sh. Never import the app or call the cloud."""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = frozenset("""
Dockerfile
requirements.txt
app/core/allowance.py
app/core/model_catalog.py
app/core/paths.py
app/core/plan_capture.py
app/core/plan_commands.py
app/core/quick_suggestions.py
app/core/recipe_choices.py
app/web/chef_quotes.py
app/web/cookbook_import.py
app/web/membership.py
app/web/server.py
app/web/workspace_search.py
app/web/static/calendar.js
app/web/static/cook.css
app/web/static/cook-voice.js
app/web/static/live-voice.js
app/web/static/model-catalog.js
app/web/static/native-agent.js
app/web/static/organize.js
app/web/static/planning-defaults.js
app/web/static/rb-mark.svg
app/web/static/row-actions.css
app/web/static/row-actions.js
app/web/static/timer.js
app/web/static/vendor/icons.js
app/web/static/vendor/pdf.worker.mjs
app/web/static/vendor/print/core.wasm.js
app/web/static/vendor/print/eng.traineddata.gz
app/web/static/vendor/print/reader.mjs
app/web/static/vendor/print/worker.min.js
app/web/static/web-update.js
app/web/templates/chat.html
app/web/templates/chef_produce.html
app/web/templates/produce/fruit.html
app/web/templates/produce/vegetables.html
""".split())
RUNTIME = re.compile(
    r'\.dockerignore|Dockerfile|requirements\.txt|app/web/static/vendor/print/eng\.traineddata\.gz'
    r'|app/(?:core|web)/(?:[\w-][\w.-]*/)*[\w-][\w.-]*\.(?:py|html|css|js|mjs|webp|svg|json|woff2|txt|png)'
)
EXCLUDED = {'state', 'docs', 'tests', '__pycache__'}


def check_version(expected):
    source = (ROOT/'app/web/server.py').read_text(encoding='utf-8')
    versions = [ast.literal_eval(node.value) for node in ast.parse(source).body
                if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'VERSION'
                                                        for t in node.targets)]
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', expected) or versions != [expected]:
        raise SystemExit('Deploy version mismatch. Match the version in app/web/server.py before deploying.')


def check_upload(lines):
    names = set()
    for line in lines:
        name = line.rstrip('\r\n').replace('\\', '/').removeprefix('./')
        path = ROOT/name
        if (not RUNTIME.fullmatch(name) or EXCLUDED.intersection(name.casefold().split('/'))
                or not path.is_file() or path.resolve() != path):
            raise SystemExit('Unexpected upload contents. Recheck .gcloudignore and runtime files.')
        names.add(name)
    missing = REQUIRED - names
    if missing:
        raise SystemExit('Upload is missing ' + ', '.join(sorted(missing)))


def traffic(status):
    return ','.join(sorted(f"{row['revisionName']}={row['percent']}" for row in status['traffic']
                          if row.get('percent', 0) > 0))


def check_preview(status, tag, prior):
    if traffic(status) != prior:
        raise SystemExit('The active traffic split changed. Inspect before continuing.')
    tagged = [row for row in status['traffic'] if row.get('tag') == tag]
    if len(tagged) != 1 or not tagged[0].get('revisionName') or not tagged[0].get('url', '').startswith('https://'):
        raise SystemExit('Preview URL or revision unavailable.')
    if tag == 'rb2-preview' and tagged[0].get('percent', 0) > 0:
        raise SystemExit('Check the isolated traffic assignment.')
    print(tagged[0]['url'], tagged[0]['revisionName'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('version').add_argument('expected')
    commands.add_parser('upload')
    commands.add_parser('traffic')
    preview = commands.add_parser('preview')
    preview.add_argument('tag')
    preview.add_argument('prior')
    commands.add_parser('health').add_argument('expected')
    args = parser.parse_args()
    if args.command == 'version':
        check_version(args.expected)
    elif args.command == 'upload':
        check_upload(sys.stdin)
    elif args.command == 'traffic':
        print(traffic(json.load(sys.stdin)['status']))
    elif args.command == 'preview':
        check_preview(json.load(sys.stdin)['status'], args.tag, args.prior)
    elif args.command == 'health':
        data = json.load(sys.stdin)
        if data.get('status') != 'healthy' or data.get('version') != args.expected:
            raise SystemExit('Preview health/version failed.')


if __name__ == '__main__':
    main()
