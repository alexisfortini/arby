"""Read-only, server-side dashboard diagnostic. Never prints account contents."""
import json
import os
import time
from collections import Counter, defaultdict
from unittest.mock import patch


def main():
    from app.core import document_store
    from app.web.server import app, user_manager
    from flask_login import login_user

    owner = os.environ.get('ARBY_OWNER_ID')
    if not owner:
        raise RuntimeError('Configure the app owner before running this diagnostic.')
    user = user_manager.get_user(owner)
    if not user:
        raise RuntimeError('The configured owner account was not found.')
    original_load = document_store.load
    calls = Counter()
    timings = defaultdict(float)

    def load(name):
        started = time.perf_counter()
        try:
            return original_load(name)
        finally:
            label = name.rsplit('/', 1)[-1]
            calls[label] += 1
            timings[label] += time.perf_counter() - started

    def read_only(work):
        if work.pending:
            raise RuntimeError('Diagnostic refused a persistent write.')

    results = []
    with patch.object(document_store, 'load', load), patch.object(document_store.UnitOfWork, 'commit', read_only):
        for _ in range(2):
            calls.clear()
            timings.clear()
            with app.test_request_context('/', base_url=os.environ.get('ARBY_PUBLIC_URL', 'https://localhost')):
                login_user(user)
                started = time.perf_counter()
                response = app.full_dispatch_request()
                elapsed = time.perf_counter() - started
                if response.status_code != 200 or b'Hello, Chef.' not in response.get_data():
                    raise RuntimeError('Dashboard did not render successfully.')
                results.append({'status': response.status_code, 'seconds': round(elapsed, 3),
                                'document_reads': dict(calls),
                                'document_seconds': {key:round(value,3) for key,value in timings.items()}})
    print(json.dumps({'dashboard_profile': results}), flush=True)


if __name__ == '__main__':
    main()
