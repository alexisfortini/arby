"""Keep private workstation artifacts and other data channels out of legacy copies."""
import re

# Path relative to the state folder, in POSIX form. No comma in this pattern
# because gcloud parses comma-separated arguments to --exclude.
EXCLUDED = (r'(?:^|/)(?:\.[^/]+|previews|__pycache__|release)(?:/|$)'
            r'|(?:^|/)[^/]*\.(?:sqlite3?|db)(?:-wal|-shm|-journal)?$'
            r'|(?:^|/)[^/]*\.(?:log|pid|lock|bundle|zip|p8|key|pem|p12)$'
            r'|(?:^|/)SHA256SUMS\.txt$')


def eligible(name):
    return bool(name and not name.endswith('/') and not re.search(EXCLUDED, name.replace('\\', '/')))


if __name__ == '__main__':
    print(EXCLUDED)
