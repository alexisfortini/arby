#!/usr/bin/env bash
set -euo pipefail
PROJECT_ID=${1:-gen-lang-client-0397594216}
REGION=us-central1
VERSION=1.0.20
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/arby/arby-app:v$VERSION"
BUCKET="arby-state-$PROJECT_ID"
TAG="release-${VERSION//./-}"
# Provision arby-flask-secret and grant the runtime service account access first.
# Local .env and state are excluded by .gcloudignore; no data sync is performed.
gcloud secrets describe arby-flask-secret --project="$PROJECT_ID" --format='value(name)' --quiet
URL=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')
gcloud builds submit --project="$PROJECT_ID" --tag="$IMAGE" --ignore-file=.gcloudignore --quiet .
gcloud run deploy arby --project="$PROJECT_ID" --region="$REGION" --image="$IMAGE" \
  --no-traffic --tag="$TAG" --max-instances=1 --memory=1Gi --concurrency=8 \
  --update-secrets=FLASK_SECRET=arby-flask-secret:latest \
  --update-env-vars="ARBY_HTTPS=true,ARBY_PUBLIC_URL=$URL,ARBY_STATE_BUCKET=$BUCKET,ARBY_STATE_ROOT=/app/state,ARBY_DATABASE=firestore,ARBY_FIRESTORE_DATABASE=arby" \
  --add-volume="name=state-vol,type=cloud-storage,bucket=$BUCKET,mount-options=metadata-cache-ttl-secs=0;stat-cache-max-size-mb=0;type-cache-max-size-mb=0" --quiet
STATUS=$(gcloud run services describe arby --project="$PROJECT_ID" --region="$REGION" --format='json(status)')
PREVIEW=$(printf '%s' "$STATUS" | python3 -c 'import json,sys; print(next(t["url"] for t in json.load(sys.stdin)["status"]["traffic"] if t.get("tag")==sys.argv[1]))' "$TAG")
REVISION=$(printf '%s' "$STATUS" | python3 -c 'import json,sys; print(next(t["revisionName"] for t in json.load(sys.stdin)["status"]["traffic"] if t.get("tag")==sys.argv[1]))' "$TAG")
curl --fail --silent --show-error "$PREVIEW/health" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("status")=="healthy" and d.get("version")==sys.argv[1], "Preview health/version failed"' "$VERSION"
LOGIN=$(curl --fail --silent --show-error "$PREVIEW/login")
[[ "$LOGIN" == *'forgot-password'* && "$LOGIN" == *"v$VERSION"* ]] || { echo 'Preview login check failed; live traffic unchanged.'; exit 1; }
gcloud run services update-traffic arby --project="$PROJECT_ID" --region="$REGION" --to-revisions="$REVISION=100" --quiet
printf 'Arby v%s is live: %s\n' "$VERSION" "$URL"
