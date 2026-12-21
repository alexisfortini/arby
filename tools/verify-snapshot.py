"""Read-only integrity check for the private pre-redesign recovery files."""
from hashlib import sha256
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REVISION = '8f2ced4806f867392ca0adc8043f62e2c87d26ff'
snapshot = ROOT / 'state' / '.snapshots' / 'before-rb-8f2ced4'


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def main():
    index = snapshot / 'SHA256SUMS.txt'
    check(index.is_file(), 'The private recovery copy is not present here. Run on the original workstation.')
    files = []
    for row in index.read_text(encoding='utf-8-sig').splitlines():
        digest, name = row.split('  ', 1)
        item = (snapshot / name).resolve()
        check(item.is_relative_to(snapshot.resolve()) and item.is_file(), 'Recovery file missing or outside the copy.')
        check(re.fullmatch('[a-fA-F0-9]{64}',digest) and sha256(item.read_bytes()).hexdigest()==digest.lower(),
              'A recovery digest differs. Preserve the original and investigate before using it.')
        files.append(item)
    for name in ('Arby-main.bundle','Arby-v1.0.21.zip','arby.sqlite3','users.json'):
        check((snapshot / name).resolve() in files, 'A core recovery item is missing.')
    print(f'{len(files)} SHA-256 checks passed.')
    git = shutil.which('git.exe' if sys.platform=='win32' else 'git')
    check(git,'Git is needed to check the history bundle.')
    repo = [git, '-c', 'safe.directory='+ROOT.as_posix(), '-C', str(ROOT), 'bundle']
    bundle = str(snapshot / 'Arby-main.bundle')
    verify = subprocess.run([*repo,'verify',bundle],capture_output=True)
    check(verify.returncode==0,'The Git bundle could not be verified here.')
    history = subprocess.run([*repo,'list-heads',bundle],capture_output=True, text=True, check=True)
    check(REVISION+' refs/heads/main' in history.stdout, 'Wrong revision in history bundle.')
    with zipfile.ZipFile(snapshot / 'Arby-v1.0.21.zip') as archive:
        check(archive.testzip() is None and 'app/web/server.py' in archive.namelist(), 'Invalid source ZIP.')
        check(archive.comment.decode()==REVISION, 'Wrong revision in source ZIP.')
    db = sqlite3.connect((snapshot/'arby.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
    try:
        check(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)], 'SQLite integrity check failed.')
    finally:
        db.close()
    print('Verified Git history, v1.0.21 source ZIP and SQLite integrity. No active data modified.')


if __name__ == '__main__':
    main()
