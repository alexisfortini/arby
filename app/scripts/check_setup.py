"""Read-only RB server checklist. No outside tests, credentials or messages."""
import argparse
import json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strict',action='store_true',help='Exit nonzero on an incomplete core setting.')
    parser.add_argument('--json',action='store_true')
    opts = parser.parse_args()
    from app.web.server import app, base_dir, VERSION
    from app.web.readiness import check_setup
    with app.app_context():
        checks=check_setup(base_dir)
    if opts.json:
        print(json.dumps({'version':VERSION,'checks':checks}, indent=2))
    else:
        print(f'RB Kitchen {VERSION} · Server configuration')
        for item in checks:
            label = 'set' if item['ok'] else ('optional' if item['optional'] else 'review')
            print(f'[{label}] {item["title"]} — {item["detail"]}')
        print('Also verify account deletion, privacy, content rights, devices, backups, costs and store review before release.')
    if opts.strict and any(not c['ok'] and not c['optional'] for c in checks):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
