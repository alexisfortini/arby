#!/usr/bin/env bash
set -euo pipefail
PROJECT_ID=${1:-gen-lang-client-0397594216}
REGION=us-central1
VERSION=2.9.1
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
# Provision arby-flask-secret and grant the runtime service account access first.
# Local .env and state are excluded by .gcloudignore; no data sync is performed.
gcloud secrets describe arby-flask-secret --project="$PROJECT_ID" --format='value(name)' --quiet
URL=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')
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
STATUS=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='json(status)')
PREVIEW=$(printf '%s' "$STATUS" | python3 -c 'import json,sys; print(next(t["url"] for t in json.load(sys.stdin)["status"]["traffic"] if t.get("tag")==sys.argv[1]))' "$TAG")
REVISION=$(printf '%s' "$STATUS" | python3 -c 'import json,sys; print(next(t["revisionName"] for t in json.load(sys.stdin)["status"]["traffic"] if t.get("tag")==sys.argv[1]))' "$TAG")
curl --fail --silent --show-error "$PREVIEW/health" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("status")=="healthy" and d.get("version")==sys.argv[1], "Preview health/version failed"' "$VERSION"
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
