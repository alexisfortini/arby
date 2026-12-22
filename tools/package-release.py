"""Build local release archives. --developer builds just the collaborator source ZIP."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
GIT = shutil.which('git.exe' if sys.platform == 'win32' else 'git')
RELEASE = ROOT/'state'/'release'
SCOPES = (
    '.dockerignore', '.env.example', '.gcloudignore', '.gitattributes', '.gitignore',
    'Dockerfile', 'README.md', 'DEVELOPMENT.md', 'RB Kitchen.cmd', 'arby', 'deploy.ps1',
    'deploy.sh', 'package.json', 'package-lock.json', 'requirements.txt', 'run_arby.sh',
    'start-rb.ps1', 'sync_data.sh', 'verify_app.py', 'app', 'docs/API_KEYS.md', 'docs/screens', 'ios', 'tests', 'tools',
)
SMALL = (
    'index.html', 'decisions.html', 'phone-test.png', 'beta-scorecard.csv', 'provider-benchmark.csv',
    'app-store/metadata/en-US/name.txt', 'app-store/metadata/en-US/subtitle.txt',
    'app-store/metadata/en-US/description.txt', 'app-store/metadata/en-US/keywords.txt',
    'app-store/metadata/en-US/promotional_text.txt',
)
DEVELOPER = (
    '.env.example', '.gitattributes', '.gitignore', 'DEVELOPMENT.md', 'docs/API_KEYS.md', 'RB Kitchen.cmd',
    'arby', 'run_arby.sh', 'start-rb.ps1', 'verify_app.py', 'requirements.txt',
    'package.json', 'package-lock.json', 'app', 'ios', 'tests',
    'tools/assets.cjs', 'tools/tailwind.cjs', 'tools/utilities.css', 'tools/check-ios.cjs',
    'tools/check_ios_files.py', 'tools/flow.cjs', 'tools/mock-speech.cjs', 'tools/mobile-check.cjs',
    'tools/qa-server.ps1', 'tools/qa-layout.ps1', 'tools/qa-flows.ps1',
)


def check(value, message):
    if not value:
        raise SystemExit(message)


def git(*args):
    check(GIT, 'Install Git to create a release archive.')
    return subprocess.check_output([GIT, '-c', 'safe.directory='+ROOT.as_posix(), '-c', 'core.autocrlf=false',
                                    *args], cwd=ROOT)


def check_contents(archive, commit):
    check(archive.testzip() is None, 'ZIP integrity failed.')
    check(archive.comment == commit, 'The archive does not match the selected commit.')
    seen = set()
    for entry in archive.infolist():
        path = PurePosixPath(entry.filename)
        check(not path.is_absolute() and '..' not in path.parts and not re.search(r'[\\:]',entry.filename)
              and not stat.S_ISLNK(entry.external_attr >> 16), 'Unexpected path in source archive.')
        check(entry.filename.casefold() not in seen, 'Duplicate archive path.')
        seen.add(entry.filename.casefold())
        name = path.name.lower()
        check(not {part.lower() for part in path.parts} & {
            '.snapshots', 'state', '.git', '.agents', '.venv', 'node_modules', 'private',
            'xcuserdata', '__pycache__', 'deriveddata', '.qa', 'credentials'
        }, 'Private data folder in archive.')
        check((not name.startswith('.env') or name == '.env.example')
              and name not in {'users.json', 'owner.xcconfig', 'service-account.json'}
              and not name.endswith(('.log','.sqlite','.sqlite3','.pem','.p8','.key','.p12','.local.xcconfig',
                                     '.mobileprovision','.ipa','.bundle','.zip','.pyc')), 'Private file in archive.')
        if not entry.is_dir() and path.suffix not in {'.png','.jpg','.webp','.woff2','.gz'}:
            data = archive.read(entry)
            if name == '.env.example':
                check(not re.search(rb'(?m)^[A-Z_]*(?:KEY|PASSWORD|SECRET|TOKEN)=[^\r\n]+', data),
                      'Non-empty credential in the example environment.')
            if entry.filename == 'RB-Kitchen/app/web/static/vendor/print/core.wasm.js':
                # The package's base64 wasm contains a random AIza sequence. Pin
                # the complete artifact from the locked npm dependency.
                check(sha256(data).hexdigest() == 'eef5f8b2f8e20e150680b20adaec4a60babafee3adbe8a94583c81fee46e8680',
                      'Check the Tesseract engine against the locked npm package.')
                continue
            check(not re.search(rb'-----BEGIN [^-]*PRIVATE KEY-----|AIza[\w_-]{32,45}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{36,}|ghp_[a-zA-Z0-9]{32,}',data),
                  'Potential credential in '+entry.filename)


def create_review(full, commit):
    result = io.BytesIO()
    with zipfile.ZipFile(result, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=8) as out:
        out.comment = commit
        for filename in SMALL:
            item = full.getinfo('RB-Kitchen/docs/launch/'+filename)
            entry = zipfile.ZipInfo('RB-Review/'+filename, item.date_time)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            out.writestr(entry, full.read(item))
        note = zipfile.ZipInfo('RB-Review/START-HERE.txt', item.date_time)
        note.external_attr = 0o100644 << 16
        out.writestr(note, (
            'Arby – owner copy\r\n\r\n'
            'Extract this folder first. Open index.html in your browser for the launch kit, '
            'phone test link and private results log. Open decisions.html for the 52 design and business choices. '
            'Both pages work offline. The app itself needs a network connection.\r\n\r\n'
            'Start with the Before launch filter. Save your decision JSON, checklist and test results separately. '
            'Restore each file on its own page. You can also save a Markdown brief to share.\r\n\r\n'
            'Use fictional data on the public test link. This folder contains no kitchen records, '
            'private answers, credentials or signed iPhone build. Project paths refer to the larger source archive.\r\n'
        ).encode('utf-8'))
    with zipfile.ZipFile(result) as small:
        check_contents(small, commit)
        check(len(small.namelist())==len(SMALL)+1,'Owner files incomplete.')
    return result.getvalue()


def publish(path, body):
    if path.exists():
        check(path.read_bytes() == body, 'An older file exists. Keep that copy or choose a new version.')
    else:
        with path.open('xb') as dest:
            dest.write(body)


def with_local_workbook(source):
    """Add only known owner assets to the two local owner archives. Never add exports."""
    files = set(SMALL) | {
        'README.md', 'app-store/listing.md', 'app-store/submission.md', 'business.md',
        'integrations.md', 'observations.md', 'operations.md', 'photography.md',
        'privacy-data-map.md', 'testing.md', 'studio/questions.json', 'studio/template.html',
        'studio/owner.html', 'studio/observations.html',
    }
    files.update(f'studio/{name}.{ext}' for name in ('owner','observations','studio') for ext in ('css','js'))
    files.update(f'studio/previews/{name}.webp' for name in (
        'ask','connections','cook','dish','draft','list','night','pantry','plan','recipes','shop','stores','welcome'))
    files.update(f'app-store/web-previews/{name}.png' for name in ('ask','cook','dish','plan','recipes','shop'))
    result = io.BytesIO(source)
    with zipfile.ZipFile(result, 'a', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in ['RB Launch Kit.cmd', *('docs/launch/'+path for path in sorted(files))]:
            path = ROOT / name
            check(path.is_file() and path.resolve() == path, 'Check local launch material · '+name)
            archive.write(path, 'RB-Kitchen/'+name)
    return result.getvalue()


def developer_source(source, commit):
    """Keep local QA, with no owner dashboard, account tools, cloud scripts or Git history."""
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source)) as src, zipfile.ZipFile(result, 'w') as out:
        check(src.comment == commit, 'Unexpected archive revision.')
        out.comment = commit
        for item in src.infolist():
            name = item.filename.removeprefix('RB-Kitchen/')
            if item.is_dir() or name in {
                'app/scripts/recover_account.py', 'app/scripts/migrate_cloud_state.py',
            }:
                continue
            data = src.read(item)
            if name == 'DEVELOPMENT.md':
                item.filename = 'RB-Kitchen/README.md'
            if name == 'package.json':
                manifest = json.loads(data)
                for script in ('owner', 'review'):
                    manifest['scripts'].pop(script, None)
                data = (json.dumps(manifest, indent=2) + '\n').encode()
            out.writestr(item, data)
    return result.getvalue()


def qa_entrypoints(root):
    """Read the local browser suite, including conditionally appended flows."""
    launcher = (root/'tools/qa-flows.ps1').read_text(encoding='utf-8')
    journeys = re.search(r"(?m)^\$journeys\s*=\s*@\(([^)]+)\)", launcher)
    check(journeys, 'Review the browser tests for the developer package.')
    names = re.findall(r"'([a-z-]+)'", journeys[1])
    names += re.findall(r"\$journeys\s*\+=\s*'([a-z-]+)'", launcher)
    check(names and not {'owner-flow', 'review-flow', 'beta-flow'}.intersection(names),
          'Expected local flows only.')
    return tuple(f'tools/{name}.cjs' for name in dict.fromkeys(names))


def check_qa_imports(root):
    """Resolve literal relative CommonJS imports using only extracted files."""
    root = root.resolve()
    pending = [root/name for name in (*qa_entrypoints(root), 'tools/mobile-check.cjs')]
    seen = set()
    relative_require = re.compile(r"""\brequire\s*\(\s*(['"])(\.{1,2}/[^'"]+)\1\s*\)""")
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        check(path.is_file(), f'Missing QA entrypoint {path.relative_to(root)}.')
        seen.add(path)
        for _, specifier in relative_require.findall(path.read_text(encoding='utf-8')):
            imported = (path.parent/specifier).resolve()
            check(imported.is_relative_to(root) and imported.is_file(),
                  f'{path.relative_to(root)} imports {specifier}, which is missing from the developer ZIP.')
            if imported.suffix in {'.js', '.cjs'}:
                pending.append(imported)
    print(f'Checked {len(seen)} QA scripts and their local imports in the extracted ZIP.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--developer', action='store_true')
    developer = parser.parse_args().developer or not (ROOT/'docs/launch/index.html').is_file()
    check(GIT, 'Install Git to create a release archive.')
    scopes = SCOPES
    if developer:
        scopes = DEVELOPER + qa_entrypoints(ROOT)
    status = subprocess.check_output([GIT, '-c','safe.directory='+ROOT.as_posix(),
        'status','--porcelain','--untracked-files=all','--',*scopes], cwd=ROOT)
    check(not status, 'Commit preview changes before packaging.')
    commit = git('rev-parse','HEAD').strip()
    version = json.loads(git('show','HEAD:package.json'))['version']
    check(re.fullmatch(r'\d+\.\d+\.\d+',version),'Unexpected version.')
    source = git('archive','--format=zip','--prefix=RB-Kitchen/',commit.decode(), '--',*scopes)
    if developer:
        source = developer_source(source, commit)
    else:
        source = with_local_workbook(source)
    with zipfile.ZipFile(io.BytesIO(source)) as full:
        check_contents(full, commit)
        if developer:
            for name in scopes:
                if name not in ('app','ios','tests','DEVELOPMENT.md'):
                    full.getinfo('RB-Kitchen/'+name)
            full.getinfo('RB-Kitchen/README.md')
            archives = [(f'Arby-Developer-{version}.zip', source)]
        else:
            archives = [(f'RB-Kitchen-{version}.zip', source), (f'RB-Review-{version}.zip', create_review(full, commit))]
        print(f'Archive · {len(full.namelist())} paths · commit {commit.decode()}',flush=True)
        with tempfile.TemporaryDirectory(prefix='rb-check-') as folder:
            full.extractall(folder)
            unpacked = Path(folder)/'RB-Kitchen'
            if developer:
                check_qa_imports(unpacked)
            commands = [['verify_app.py'], ['tools/check_ios_files.py'], ['-m','unittest','discover','-s','tests']]
            if not developer:
                commands.insert(1, ['tools/check-launch.py'])
            for command in commands:
                subprocess.run([sys.executable,'-X','utf8',*command],check=True,cwd=unpacked)
    RELEASE.mkdir(parents=True,exist_ok=True)
    checksums = []
    for name, body in archives:
        output=RELEASE/name
        publish(output,body)
        checksums.append(sha256(body).hexdigest()+'  '+output.name)
        print(output.name+' · '+str(len(body))+' bytes')
    prefix = 'Arby-Developer-SHA256SUMS' if developer else 'SHA256SUMS'
    publish(RELEASE/f'{prefix}-{version}.txt', ('\n'.join(checksums)+'\n').encode('ascii'))
    print('Verified the release and tested the extracted source.')


if __name__ == '__main__':
    main()
