"""Local administrator recovery. Requires filesystem access to this installation."""
import argparse
import sys
import os
from pathlib import Path
from urllib.parse import urlparse

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from app.core.user_manager import UserManager

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Create a single-use Arby password recovery link (30-minute expiry).')
    parser.add_argument('email', help='The account email address')
    parser.add_argument('--url', default='http://localhost:5005', help='Trusted Arby base URL')
    args = parser.parse_args()
    if os.environ.get('K_SERVICE') or os.environ.get('ARBY_DATABASE')=='firestore' or os.environ.get('ARBY_STATE_BUCKET') or os.environ.get('ARBY_PREVIEW_CHANNEL'):
        parser.error('Use this recovery helper only on the local installation.')
    parsed = urlparse(args.url)
    if (parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username
            or parsed.password or parsed.query or parsed.fragment
            or (parsed.scheme == 'http' and parsed.hostname not in ('localhost', '127.0.0.1'))):
        parser.error('Use an http:// or https:// Arby URL.')
    from app.core.paths import data_home
    token = UserManager(str(data_home())).create_reset_token(args.email)
    if not token:
        parser.exit(1, 'No account matches that email on this installation.\n')
    print(f'{args.url.rstrip("/")}/reset-password#token={token}')
