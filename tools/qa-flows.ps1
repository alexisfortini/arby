# Each browser gets an empty database and throws away its fake accounts.
param(
    [ValidateSet('chrome','webkit')][string]$Browser='chrome',
    [ValidateRange(320,1800)][int]$Width=390,
    [switch]$Audit,
    [switch]$Catalog,
    [switch]$Dark
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
& .\tools\qa-server.ps1
$env:RB_TEST_URL='http://127.0.0.1:5017'
$env:RB_WIDTH="$Width"
$env:RB_BROWSER=$Browser
$env:RB_THEME=if ($Dark) {'dark'} else {'light'}
$env:RB_AUDIT=if ($Audit) {'1'} else {'0'}
$env:RB_CATALOG=if ($Catalog) {'1'} else {'0'}
$failures=@()
$journeys=@('journeys','kitchen-flow','receipt-flow','assistant-flow','ask-library-flow','chat-recovery-flow','voice-flow','saved-plan-flow','paste-plan-flow','range-flow','recipe-flow','ideas-flow','pdf-flow','cookbook-flow','print-flow','cook-flow','cooking-tab-flow','account-flow','sharing-flow','offline-flow','phone-flow','native-agent-flow','organize-flow','viewport-flow','swipe-flow','first-meal-flow','update-flow','long-flow')
$journeys+='produce-flow'
if ($Browser -eq 'chrome') { $journeys+='passkey-flow' }
foreach ($journey in $journeys) {
    # Preserve the normal registration limits, even in our disposable test databases.
    if ($journey -in @('saved-plan-flow','range-flow','cooking-tab-flow','account-flow','phone-flow','first-meal-flow','passkey-flow')) { & .\tools\qa-server.ps1 }
    node "tools/$journey.cjs"
    if ($LASTEXITCODE -ne 0) { $failures+=$journey }
}
if ($failures.Count -gt 0) { throw "Failed checks · $($failures -join ', ')" }
Write-Output "All $Browser journeys passed at $Width px"
