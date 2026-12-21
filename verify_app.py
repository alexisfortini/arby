"""Verify Arby's pinned runtime without opening a kitchen or contacting a provider."""
import importlib.metadata as packages
from pathlib import Path
import sys


def main():
    if sys.version_info < (3, 11):
        raise SystemExit('Arby needs Python 3.11 or newer. Use Python 3.12 if available.')
    requirements = Path(__file__).resolve().with_name('requirements.txt')
    updates = []
    for line in requirements.read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name, expected = line.strip().split('==')
            try:
                if packages.version(name) == expected:
                    continue
            except packages.PackageNotFoundError:
                pass
            updates.append(line)
    if updates:
        raise SystemExit('Arby dependencies to install or update · ' + ', '.join(updates))
    print('Arby runtime dependencies verified.')


if __name__ == '__main__':
    main()
