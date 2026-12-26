"""Run with python tools/test_deploy.py. No gcloud installation or network needed."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from check_deploy import REQUIRED, ROOT, check_upload, check_version

VERSION = json.loads((ROOT/'package.json').read_text(encoding='utf-8'))['version']
SERVICE = 'https://arby.example.invalid'
PREVIEW = 'https://rb2-preview---arby.example.invalid'
CURRENT = {'url': SERVICE, 'traffic': [{'revisionName': 'current', 'percent': 100}]}
STAGED = {'url': SERVICE, 'traffic': [*CURRENT['traffic'], {
    'revisionName': 'candidate', 'tag': 'rb2-preview', 'url': PREVIEW
}]}
LOGIN = f'forgot-password v{VERSION} Use a separate Arby beta account'

# Stub every network entry point. Both wrappers start outside the simulated checkout.
BASH = r"""
python3() { "$TEST_PYTHON" "$@"; }
gcloud() {
  printf '%s\n' "$*" >> calls.txt
  case "$*" in
    'meta list-files-for-upload .') printf '%s\n' "$FILES" ;;
    'secrets versions describe '*) echo ENABLED ;;
    *'--format=value(status.url)'*) echo "$SERVICE" ;;
    *'--format=json(status)'*) if [[ -f deployed ]]; then echo "$AFTER"; else echo "$BEFORE"; fi ;;
    'run deploy '*) : > deployed ;;
  esac
}
curl() {
  case "$*" in
    *'/health') echo "$HEALTH" ;;
    *'/login') echo "$LOGIN" ;;
    *) return 1 ;;
  esac
}
source "repo/deploy.sh" test --isolated-beta
"""
POWERSHELL = r"""
$ErrorActionPreference = 'Stop'
Set-Alias python $env:TEST_PYTHON
Set-Alias python3 $env:TEST_PYTHON
function gcloud.cmd { gcloud @args }
function gcloud {
    $command = $args -join ' '
    Add-Content -Path calls.txt -Value $command
    switch -Wildcard ($command) {
        'meta list-files-for-upload .' { $env:FILES -split '\n' }
        'secrets versions describe *' { 'ENABLED' }
        'run services describe *' { if (Test-Path deployed) { $env:AFTER } else { $env:BEFORE } }
        'run deploy *' { Set-Content deployed yes }
    }
}
function Invoke-RestMethod { $env:HEALTH | ConvertFrom-Json }
function Invoke-WebRequest { [pscustomobject]@{ Content = $env:LOGIN } }
& ./repo/deploy.ps1 -Project test -IsolatedBeta
"""


class DeployTest(unittest.TestCase):
    def test_release_inputs(self):
        check_version(VERSION)
        self.assertIn('app/web/static/native-agent.js', REQUIRED)
        check_upload('.\\' + name.replace('/', '\\') for name in REQUIRED)
        for name in ['deploy.sh', 'deploy.ps1']:
            self.assertRegex((ROOT/name).read_text(), rf"(?m)(?:^VERSION=|\$Version = '){re.escape(VERSION)}(?:'|$)")

    def test_unsafe_runtime_paths(self):
        for name in ['app/web/../../state/data.json', 'app/web/.env.py', 'app/core/docs/note.txt',
                     'app/web/state/entry.json', 'app/web/__pycache__/x.py', 'app/scripts/private.py',
                     '../app/web/server.py', 'app/web/templates/profile.key', 'app/web/tests/deploy.js']:
            with self.subTest(name=name), self.assertRaisesRegex(SystemExit, 'Unexpected upload'):
                check_upload([name])

    @unittest.skipUnless(os.environ.get('ARBY_TEST_BASH') or shutil.which('bash'), 'Bash unavailable')
    def test_bash(self):
        self.exercise([os.environ.get('ARBY_TEST_BASH') or shutil.which('bash'), '-c', BASH])

    @unittest.skipUnless(shutil.which('pwsh'), 'PowerShell unavailable')
    def test_powershell(self):
        self.exercise([shutil.which('pwsh'), '-NoProfile', '-NonInteractive', '-Command', POWERSHELL])

    def exercise(self, command):
        for case in ('version', 'unexpected', 'missing', 'traffic', 'health', 'login', 'success'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                base = Path(temp)
                repo = base/'repo'
                for path in REQUIRED:
                    (repo/path).parent.mkdir(exist_ok=True, parents=True)
                    (repo/path).touch()
                (repo/'tools').mkdir()
                for path in ('deploy.sh', 'deploy.ps1', 'tools/check_deploy.py'):
                    shutil.copyfile(ROOT/path, repo/path)
                version = '0.0.0' if case == 'version' else VERSION
                (repo/'app/web/server.py').write_text(f"VERSION = '{version}'\n")
                files = set(REQUIRED)
                if case == 'missing':
                    files.remove('app/web/static/native-agent.js')
                if case == 'unexpected':
                    files.add('state/private.json')
                def service(status):
                    return json.dumps({'status': status, 'spec': {'template': {'spec': {
                        'containers': [{'volumeMounts': [{'name': 'state-vol', 'mountPath': '/app/state'}]}]
                    }}}})
                env = dict(os.environ, TEST_PYTHON=sys.executable, FILES='\n'.join(sorted(files)),
                           PATH=str(Path(command[0]).parent), SERVICE=SERVICE,
                           BEFORE=service(CURRENT), AFTER=service(STAGED),
                           HEALTH=json.dumps({'status': 'healthy', 'version': VERSION}), LOGIN=LOGIN)
                if case == 'traffic':
                    env['AFTER'] = env['AFTER'].replace('"current"', '"wrong"')
                if case == 'health':
                    env['HEALTH'] = '{}'
                if case == 'login':
                    env['LOGIN'] = f'forgot-password v{VERSION}'
                result = subprocess.run(command, cwd=base, env=env, capture_output=True, text=True, timeout=25)
                log = (repo/'calls.txt').read_text() if (repo/'calls.txt').exists() else ''
                self.assertFalse((base/'calls.txt').exists(), 'unanchored checkout')
                self.assertNotIn('update-traffic', log)
                self.assertEqual(result.returncode == 0, case == 'success', result.stdout + result.stderr)
                if case == 'version':
                    self.assertFalse(log)
                    self.assertIn('version mismatch', result.stderr)
                elif case in ('missing', 'unexpected'):
                    self.assertEqual(log.splitlines(), ['meta list-files-for-upload .'])
                else:
                    self.assertIn('builds submit', log)
                    self.assertIn('--no-traffic', log)
                    self.assertIn('--tag=rb2-preview', log)
                    self.assertIn('ARBY_PREVIEW_CHANNEL=rb2', log)
                    if case == 'success':
                        self.assertIn(PREVIEW, result.stdout)


if __name__ == '__main__':
    unittest.main()
