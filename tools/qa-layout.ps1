# Audit responsive layouts with a disposable local kitchen. Run after qa-flows.ps1.
param(
    [ValidateSet('chrome','webkit')][string]$Browser='chrome',
    [switch]$Dark,
    [switch]$Keep,
    [switch]$SkipAudit,
    [string]$Sizes='mini,mobile,large,landscape,tablet,laptop,desktop'
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
& .\tools\qa-server.ps1
$env:RB_TEST_URL='http://127.0.0.1:5017'
$env:RB_BROWSER=$Browser
$env:RB_SIZES=$Sizes
$env:RB_THEME=if ($Dark) {'dark'} else {'light'}
$env:RB_KEEP=if ($Keep) {'1'} else {'0'}
$env:RB_AUDIT=if ($SkipAudit) {'0'} else {'1'}
$env:RB_SIGNED_IN='0'
$public='/','/login','/register','/forgot-password','/help','/privacy','/terms','/admin/login'
node tools/mobile-check.cjs @public
if ($LASTEXITCODE -ne 0) { throw 'Check the public page results.' }
$env:RB_SIGNED_IN='1'
$kitchen='/','/calendar','/calendar?view=month','/calendar/planning','/calendar/organize','/plan/view','/plan/cook','/plan/grocery','/pantry','/library','/inspiration/rigatoni','/library/add','/library/import-review?kind=text','/ideas','/cooking','/history','/settings','/settings?tab=data','/settings?tab=models','/settings?tab=connections','/settings/pro','/settings/compare','/settings?tab=account','/settings?tab=notifications','/settings?tab=system','/settings/security','/settings/backups','/household','/library/trash','/library/ignored'
node tools/mobile-check.cjs @kitchen
if ($LASTEXITCODE -ne 0) { throw 'Check the kitchen page results.' }
$count=($public.Count+$kitchen.Count)*$Sizes.Split(',').Count
Write-Output "$count layout checks passed in $Browser · $env:RB_THEME"
