"""Single-command loopback development server. No hosted secrets or debug console."""
import os
import sys


def main():
    if os.environ.get('K_SERVICE') or os.environ.get('ARBY_DATABASE') == 'firestore' or os.environ.get('ARBY_STATE_BUCKET'):
        raise SystemExit('Use a local SQLite kitchen for development.')
    os.environ.update(ARBY_ENV='development', ARBY_HTTPS='false',
                      ARBY_DATABASE='sqlite', ARBY_STATE_BUCKET='', ARBY_ALLOW_ENV_KEYS='false')
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5005
    # WebAuthn accepts a loopback hostname, but rejects a numeric IP as an RP ID.
    os.environ['ARBY_PUBLIC_URL'] = f'http://localhost:{port}'
    from app.web.server import app
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.jinja_env.auto_reload = True
    from pathlib import Path
    from flask import abort, send_file, request

    @app.get('/launch')
    @app.get('/decisions')
    def owner_review():
        # This document stays outside the deployed web tree, including its source files.
        page = 'index.html' if request.path == '/launch' else 'decisions.html'
        review = Path(__file__).resolve().parents[2] / 'docs' / 'launch' / page
        if not review.is_file() or request.remote_addr != '127.0.0.1' or request.host not in {
            f'127.0.0.1:{port}', f'localhost:{port}'
        }:
            abort(404)
        response = send_file(review, mimetype='text/html', conditional=False)
        response.headers['Content-Security-Policy'] = "frame-ancestors 'none'; connect-src 'none'"
        return response

    app.run(host='127.0.0.1', port=port, debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
