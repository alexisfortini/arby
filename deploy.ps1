# Deploy an explicitly tagged revision. -IsolatedBeta never promotes or reads production records.
param(
    [string]$Project = 'gen-lang-client-0397594216',
    [string]$Region = 'us-central1',
    [ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version = '2.10.5',
    [switch]$StageOnly,
    [switch]$IsolatedBeta,
    [switch]$MigrationWindow
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($IsolatedBeta -and $MigrationWindow) { throw 'The isolated preview cannot run migrations.' }
$arbyService = 'arby'
$arbyBucket = "arby-state-$Project"
$arbyImage = "$Region-docker.pkg.dev/$Project/arby/arby-app:v$Version"
$arbyTag = 'release-' + $Version.Replace('.', '-')
$arbyMigration = if ($MigrationWindow) { 'true' } else { 'false' }

function Invoke-ArbyCloud {
    param([string[]]$Arguments)
    if ($IsWindows -or $env:OS -eq 'Windows_NT') { & gcloud.cmd @Arguments }
    else { & gcloud @Arguments }
    if ($LASTEXITCODE -ne 0) { throw "Cloud command failed · $($Arguments[0..1] -join ' ')" }
}

function Read-ArbyDeployment {
    Invoke-ArbyCloud -Arguments @('run','services','describe',$arbyService,"--project=$Project","--region=$Region",'--format=json','--quiet') | ConvertFrom-Json
}

function Get-ArbyTrafficSplit($Deployment) {
    @( $Deployment.status.traffic | Where-Object { $_.percent -gt 0 } | ForEach-Object { "$($_.revisionName)=$($_.percent)" } | Sort-Object ) -join ','
}

# Fail closed if the allowlist would upload anything outside the runtime tree.
$upload = @(Invoke-ArbyCloud -Arguments @('meta','list-files-for-upload','.') | ForEach-Object { $_.Replace('\','/') -replace '^\./','' })
if ($upload | Where-Object {$_ -notmatch '^(\.dockerignore|Dockerfile|requirements\.txt|app/(core|web)/.+\.(py|html|css|js|mjs|webp|svg|json|woff2|txt|png)|app/web/static/vendor/print/eng\.traineddata\.gz)$' -or $_ -match '(^|/)(state|\.env|\.git|\.venv|docs|tests|__pycache__)(/|$)'}) {
    throw 'Unexpected upload contents. Recheck .gcloudignore.'
}
foreach ($required in @('app/web/static/rb-mark.svg','app/web/static/model-catalog.js','app/core/model_catalog.py','app/core/recipe_choices.py','app/core/quick_suggestions.py','app/web/static/organize.js','app/core/allowance.py','app/web/membership.py','app/web/static/calendar.js','app/web/static/planning-defaults.js','app/web/static/web-update.js','app/web/static/row-actions.js','app/web/static/row-actions.css','app/web/static/live-voice.js','app/web/static/cook-voice.js','app/web/static/cook.css','app/web/cookbook_import.py','app/core/plan_commands.py','app/web/static/timer.js','app/core/plan_capture.py','app/web/static/vendor/print/worker.min.js','app/web/static/vendor/print/core.wasm.js','app/web/static/vendor/print/eng.traineddata.gz','app/web/static/vendor/print/reader.mjs','Dockerfile','requirements.txt','app/web/server.py','app/web/static/vendor/icons.js','app/web/static/vendor/pdf.worker.mjs','app/core/paths.py','app/web/templates/chat.html',
    'app/web/chef_quotes.py','app/web/templates/chef_produce.html','app/web/templates/produce/fruit.html','app/web/templates/produce/vegetables.html')) {
    if ($upload -notcontains $required) { throw "Upload is missing $required" }
}

Invoke-ArbyCloud -Arguments @('secrets','describe','arby-flask-secret',"--project=$Project",'--format=value(name)','--quiet')
$prior = Read-ArbyDeployment
$arbyUrl = $prior.status.url
if (-not $arbyUrl.StartsWith('https://')) { throw 'Expected an existing HTTPS Cloud Run service.' }
if (-not ($prior.spec.template.spec.containers.volumeMounts | Where-Object { $_.name -eq 'state-vol' -and $_.mountPath -eq '/app/state' })) {
    throw 'The existing media mount must be present at /app/state.'
}
$priorSplit=Get-ArbyTrafficSplit $prior
if (-not $IsolatedBeta -and ($prior.spec.template.spec.containers.env | Where-Object { $_.valueFrom.secretKeyRef.name -eq 'arby-beta-credentials' })) {
    throw 'Select independent production credential bindings before staging outside the beta channel.'
}
$ownerSetting=''
$channel=''
$secretBindings='FLASK_SECRET=arby-flask-secret:latest'
if ($IsolatedBeta) {
    $StageOnly=$true
    $channel='rb2'
    $ownerSetting=',ARBY_APPLE_APP_ID=AA6L2H3F7W.com.alexisfortini.arby.beta'
    # Isolated beta IDs are independent of production. Never infer from email at runtime.
    $betaOwnerPath=Join-Path $PSScriptRoot '.venv/beta-owner-id'
    if (Test-Path -LiteralPath $betaOwnerPath) {
        $betaOwner=(Get-Content -LiteralPath $betaOwnerPath -Raw).Trim()
        if ($betaOwner -notmatch '^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$') { throw 'Invalid beta owner ID.' }
        $ownerSetting+=",ARBY_OWNER_ID=$betaOwner,ARBY_INCLUDED_PROVIDER=google"
    }
    $keyStatus=Invoke-ArbyCloud -Arguments @('secrets','versions','describe','1','--secret=arby-beta-credentials',"--project=$Project",'--format=value(state)','--quiet')
    if ($keyStatus -ne 'ENABLED') { throw 'The independent beta credential key must be available.' }
    $secretBindings+=',ARBY_CREDENTIAL_SECRET=arby-beta-credentials:1'
    $arbyTag='rb2-preview'
    $arbyImage += '-preview'
    $arbyUrl = $arbyUrl.Replace('https://',"https://$arbyTag---")
} elseif (Test-Path -LiteralPath '.venv/cloud-owner-id') {
    $owner=(Get-Content -LiteralPath '.venv/cloud-owner-id' -Raw).Trim()
    if ($owner -notmatch '^[a-f0-9-]{36}$') { throw 'Invalid owner ID.' }
    $ownerSetting=",ARBY_OWNER_ID=$owner"
}
Write-Output "Building $arbyImage from $($upload.Count) runtime files"
Invoke-ArbyCloud -Arguments @('builds','submit',"--project=$Project","--tag=$arbyImage",'--ignore-file=.gcloudignore','--quiet','.')
Invoke-ArbyCloud -Arguments @(
    'run','deploy',$arbyService,"--project=$Project","--region=$Region","--image=$arbyImage",
    '--no-traffic',"--tag=$arbyTag",'--max-instances=1','--memory=1Gi','--concurrency=8','--session-affinity',
    "--update-secrets=$secretBindings",
    "--update-env-vars=ARBY_ENV=production,ARBY_PREVIEW_CHANNEL=$channel,ARBY_HTTPS=true,ARBY_PUBLIC_URL=$arbyUrl,ARBY_STATE_BUCKET=$arbyBucket,ARBY_STATE_ROOT=/app/state,ARBY_DATABASE=firestore,ARBY_FIRESTORE_DATABASE=arby,ARBY_MIGRATING=$arbyMigration,ARBY_ALLOW_ENV_KEYS=false,ARBY_ALLOW_SHARED_PDFS=false$ownerSetting",
    '--quiet'
)
$arbyDeployment=Read-ArbyDeployment
$staged = $arbyDeployment.status.traffic | Where-Object { $_.tag -eq $arbyTag }
$arbyPreview = $staged.url
$arbyRevision = $staged.revisionName
if (-not $arbyPreview -or -not $arbyRevision) { throw 'Preview URL or revision unavailable.' }
if ((Get-ArbyTrafficSplit $arbyDeployment) -ne $priorSplit) { throw 'The active traffic split changed. Inspect before continuing.' }
if ($IsolatedBeta -and ($arbyUrl -ne $arbyPreview -or $staged.percent -gt 0)) { throw 'Check the isolated test URL or traffic assignment.' }
$arbyHealth = Invoke-RestMethod -Uri "$arbyPreview/health" -TimeoutSec 60
if ($arbyHealth.status -ne 'healthy' -or $arbyHealth.version -ne $Version) { throw 'Health/version check failed.' }
$arbyLogin = Invoke-WebRequest -Uri "$arbyPreview/login" -TimeoutSec 60 -UseBasicParsing
if ($arbyLogin.Content -notmatch 'forgot-password' -or $arbyLogin.Content -notmatch "v$([regex]::Escape($Version))") { throw 'Preview login check failed.' }
if ($IsolatedBeta -ne ($arbyLogin.Content -match 'Use a separate Arby beta account')) { throw 'Data channel verification failed.' }
if ($StageOnly -or $IsolatedBeta) {
    Write-Output "Staged revision $arbyRevision | $arbyPreview | Active traffic $priorSplit"
    return
}
Invoke-ArbyCloud -Arguments @('run','services','update-traffic',$arbyService,"--project=$Project","--region=$Region","--to-revisions=$arbyRevision=100",'--quiet')
Write-Output "Arby v$Version is live at $arbyUrl"
