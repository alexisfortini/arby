param(
    [string]$Project = 'gen-lang-client-0397594216',
    [string]$Region = 'us-central1',
    [string]$Version = '1.0.18',
    [switch]$StageOnly,
    [switch]$MigrationWindow
)
$ErrorActionPreference = 'Stop'
$arbyService = 'arby'
$arbyBucket = "arby-state-$Project"
$arbyImage = "$Region-docker.pkg.dev/$Project/arby/arby-app:v$Version"
$arbyTag = 'release-' + $Version.Replace('.', '-')
$arbyMigration = if ($MigrationWindow) { 'true' } else { 'false' }

function Invoke-ArbyCloud {
    param([string[]]$Arguments)
    & gcloud @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Cloud command failed: $($Arguments[0..1] -join ' '). Deployment stopped." }
}

# Prerequisite: arby-flask-secret exists, has a version, and the service account
# has Secret Manager Secret Accessor on this secret. Never upload local state.
Invoke-ArbyCloud -Arguments @('secrets','describe','arby-flask-secret',"--project=$Project",'--format=value(name)','--quiet')
$arbyOwnerValue = ''
if (Test-Path -LiteralPath '.venv/cloud-owner-id') {
  $arbyOwner = (Get-Content -LiteralPath '.venv/cloud-owner-id' -Raw).Trim()
  if ($arbyOwner -notmatch '^[a-f0-9-]{36}$') { throw 'Invalid owner id.' }
  $arbyOwnerValue = ",ARBY_OWNER_ID=$arbyOwner"
}
$arbyUrl = Invoke-ArbyCloud -Arguments @('run','services','describe',$arbyService,"--project=$Project","--region=$Region",'--format=value(status.url)')
Invoke-ArbyCloud -Arguments @('builds','submit',"--project=$Project","--tag=$arbyImage",'--ignore-file=.gcloudignore','--quiet','.')
Invoke-ArbyCloud -Arguments (@(
    'run','deploy',$arbyService,"--project=$Project","--region=$Region","--image=$arbyImage",
    '--no-traffic',"--tag=$arbyTag",'--max-instances=1','--memory=1Gi','--concurrency=8',
    '--update-secrets=FLASK_SECRET=arby-flask-secret:latest',
    "--update-env-vars=ARBY_HTTPS=true,ARBY_PUBLIC_URL=$arbyUrl,ARBY_STATE_BUCKET=$arbyBucket,ARBY_STATE_ROOT=/app/state,ARBY_DATABASE=firestore,ARBY_FIRESTORE_DATABASE=arby,ARBY_MIGRATING=$arbyMigration$arbyOwnerValue",
    "--add-volume=name=state-vol,type=cloud-storage,bucket=$arbyBucket,mount-options=metadata-cache-ttl-secs=0;stat-cache-max-size-mb=0;type-cache-max-size-mb=0",
    '--quiet'
))
$arbyDeployment = Invoke-ArbyCloud -Arguments @('run','services','describe',$arbyService,"--project=$Project","--region=$Region",'--format=json(status)') | ConvertFrom-Json
$arbyPreview = ($arbyDeployment.status.traffic | Where-Object { $_.tag -eq $arbyTag }).url
if (-not $arbyPreview) { throw 'Preview URL unavailable. Live traffic was not changed.' }
$arbyHealth = Invoke-RestMethod -Uri "$arbyPreview/health" -TimeoutSec 60
if ($arbyHealth.status -ne 'healthy' -or $arbyHealth.version -ne $Version) { throw 'Preview health/version check failed. Live traffic was not changed.' }
$arbyLogin = Invoke-WebRequest -Uri "$arbyPreview/login" -TimeoutSec 60
if ($arbyLogin.Content -notmatch 'forgot-password' -or $arbyLogin.Content -notmatch "v$([regex]::Escape($Version))") { throw 'Preview login check failed. Live traffic was not changed.' }
$arbyRevision = ($arbyDeployment.status.traffic | Where-Object { $_.tag -eq $arbyTag }).revisionName
if (-not $arbyRevision) { throw 'Preview revision unavailable. Live traffic was not changed.' }
if ($StageOnly) { Write-Output "Staged revision: $arbyRevision | Preview: $arbyPreview"; return }
Invoke-ArbyCloud -Arguments @('run','services','update-traffic',$arbyService,"--project=$Project","--region=$Region","--to-revisions=$arbyRevision=100",'--quiet')
Write-Output "Arby v$Version is live: $arbyUrl"
