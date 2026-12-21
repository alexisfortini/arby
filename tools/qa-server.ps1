# Run browser tests without writing to the developer's account or normal database.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$env:ARBY_LOCAL_HOME=Join-Path $PWD ('state\.qa\kitchen-' + [guid]::NewGuid().ToString('N'))
$env:ARBY_PREVIEW_CHANNEL=''
$env:FLASK_SECRET=''
$env:REGISTRATION_SECRET=''
$env:ARBY_OWNER_ID=''
$env:ADMIN_PASSWORD=''
$env:EMAIL_PASSWORD=''
$env:INSTACART_API_KEY=''
$env:THEMEALDB_API_KEY=''
$env:SPOONACULAR_API_KEY=''
$env:ARBY_CREDENTIAL_SECRET=''
& .\start-rb.ps1 -Port 5017 -Restart
