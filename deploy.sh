#!/usr/bin/env bash
set -euo pipefail
CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PROJECT_ID=${1:-gen-lang-client-0397594216}
REGION=us-central1
VERSION=2.11.0
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/arby/arby-app:v$VERSION"
BUCKET="arby-state-$PROJECT_ID"
TAG="release-${VERSION//./-}"
MODE=${2:-release}
CHANNEL=""
BETA_APP_ID=""
case "$MODE" in
  --isolated-beta) CHANNEL=rb2; TAG=rb2-preview; IMAGE="$IMAGE-preview" ;;
  --stage-only|release) ;;
  *) echo 'Use --isolated-beta, --stage-only or release.' >&2; exit 2 ;;
esac
PYTHON=python3
if [[ -x .venv/bin/python ]]; then PYTHON=.venv/bin/python
elif [[ -x .venv/Scripts/python.exe ]]; then PYTHON=.venv/Scripts/python.exe
fi
check_deploy() { "$PYTHON" tools/check_deploy.py "$@"; }
check_deploy version "$VERSION"
gcloud meta list-files-for-upload . | check_deploy upload

# Provision arby-flask-secret and grant the runtime service account access first.
# Local .env and state are excluded by .gcloudignore; no data sync is performed.
gcloud secrets describe arby-flask-secret --project="$PROJECT_ID" --format='value(name)' --quiet
URL=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')
[[ "$URL" == https://* ]] || { echo 'Expected an existing HTTPS Cloud Run service.' >&2; exit 1; }
read_traffic() {
  gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='json(status)'
}
PRIOR_SPLIT=$(read_traffic | check_deploy traffic)
SECRET_BINDINGS='FLASK_SECRET=arby-flask-secret:latest'
if [[ "$CHANNEL" == rb2 ]]; then
  URL="https://$TAG---${URL#https://}"
  BETA_APP_ID=',ARBY_APPLE_APP_ID=AA6L2H3F7W.com.alexisfortini.arby.beta'
  STATUS=$(gcloud secrets versions describe 1 --secret=arby-beta-credentials --project="$PROJECT_ID" --format='value(state)' --quiet)
  [[ "$STATUS" == ENABLED ]] || { echo 'Beta credentials unavailable.' >&2; exit 1; }
  SECRET_BINDINGS+=',ARBY_CREDENTIAL_SECRET=arby-beta-credentials:1'
else
  BINDINGS=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='json(spec.template.spec.containers)')
  [[ "$BINDINGS" != *'arby-beta-credentials'* ]] || { echo 'Separate beta credentials before staging a production release.' >&2; exit 1; }
fi
gcloud builds submit --project="$PROJECT_ID" --tag="$IMAGE" --ignore-file=.gcloudignore --quiet .
gcloud run deploy arby --project="$PROJECT_ID" --region="$REGION" --image="$IMAGE" \
  --no-traffic --tag="$TAG" --max-instances=1 --memory=1Gi --concurrency=8 --session-affinity \
  --update-secrets="$SECRET_BINDINGS" \
  --update-env-vars="ARBY_ENV=production,ARBY_PREVIEW_CHANNEL=$CHANNEL,ARBY_MIGRATING=false,ARBY_ALLOW_ENV_KEYS=false,ARBY_ALLOW_SHARED_PDFS=false,ARBY_HTTPS=true,ARBY_PUBLIC_URL=$URL,ARBY_STATE_BUCKET=$BUCKET,ARBY_STATE_ROOT=/app/state,ARBY_DATABASE=firestore,ARBY_FIRESTORE_DATABASE=arby$BETA_APP_ID" \
  --quiet
STAGED=$(read_traffic | check_deploy preview "$TAG" "$PRIOR_SPLIT")
read -r PREVIEW REVISION <<< "$STAGED"
curl --fail --silent --show-error "$PREVIEW/health" | check_deploy health "$VERSION"
LOGIN=$(curl --fail --silent --show-error "$PREVIEW/login")
[[ "$LOGIN" == *'forgot-password'* && "$LOGIN" == *"v$VERSION"* ]] || { echo 'Preview login check failed; live traffic unchanged.'; exit 1; }
if [[ "$MODE" == --isolated-beta ]]; then
  [[ "$LOGIN" == *'Use a separate Arby beta account'* && "$URL" == "$PREVIEW" ]] || { echo 'Preview channel mismatch.' >&2; exit 1; }
elif [[ "$LOGIN" == *'Use a separate Arby beta account'* ]]; then
  echo 'Cannot promote an isolated test revision.' >&2
  exit 1
fi
if [[ "$MODE" != release ]]; then
  printf 'Staged revision %s · %s\n' "$REVISION" "$PREVIEW"
  exit 0
fi
gcloud run services update-traffic arby --project="$PROJECT_ID" --region="$REGION" --to-revisions="$REVISION=100" --quiet
printf 'Arby v%s is live: %s\n' "$VERSION" "$URL"
