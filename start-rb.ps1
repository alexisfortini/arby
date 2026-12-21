param(
    [ValidateRange(1024,65535)][int]$Port=5005,
    [switch]$Restart,
    [switch]$Stop
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if ($Restart -or $Stop) {
    # Limit shutdown to the exact virtual environment command created below.
    $commandPattern='^"?' + [regex]::Escape($python) + '"? -X utf8 -m app\.scripts\.preview ' + $Port + '$'
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
        $_.CommandLine -match $commandPattern
    })
    if ($running.Count -gt 1) { throw 'More than one matching preview process. Check the port before restarting.' }
    foreach ($proc in $running) {
        $children=Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.ProcessId) AND Name='python.exe'" | Where-Object {
            $_.CommandLine -match (' -X utf8 -m app\.scripts\.preview ' + $Port + '$')
        }
        foreach ($child in $children) { Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue }
        Stop-Process -Id $proc.ProcessId -ErrorAction SilentlyContinue
        Write-Output "Stopped the Arby preview on port $Port."
    }
    if ($Stop) { return }
}
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host 'Creating a local Python environment for Arby'
    python -m venv .venv
    if ($LASTEXITCODE) { throw 'Install Python 3.11 or newer, then retry.' }
}
$url = "http://localhost:$Port"
$probe = "http://127.0.0.1:$Port/health"
try { $existing = Invoke-RestMethod $probe -TimeoutSec 2 } catch { $existing = $null }
if ($existing -and $existing.status -eq 'healthy') {
    if ($Restart) { throw "Port $Port is already used by another process. Choose -Port with a different port." }
    Write-Output "Arby $($existing.version) is already running at $url"
    return
}
& $python -X utf8 verify_app.py
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    & $python -X utf8 verify_app.py
    if ($LASTEXITCODE) { throw 'Arby dependencies need attention. Check verify_app.py.' }
}
$log = Join-Path $PSScriptRoot 'state'
New-Item -ItemType Directory -Force -Path $log | Out-Null
$process = Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -ArgumentList @('-X','utf8','-m','app.scripts.preview',"$Port") -RedirectStandardOutput (Join-Path $log "preview-$Port.log") -RedirectStandardError (Join-Path $log "preview-$Port-error.log") -PassThru
for ($attempt=0; $attempt -lt 45; $attempt++) {
    if ($process.HasExited) { throw "Arby did not start. Check state\preview-$Port-error.log." }
    try { $status = Invoke-RestMethod $probe -TimeoutSec 2 } catch { $status = $null }
    if ($status -and $status.status -eq 'healthy') {
        Write-Output "Arby $($status.version) is ready at $url (process $($process.Id))"
        if ($Port -eq 5005 -and (Test-Path -LiteralPath 'docs/launch/index.html')) {
            Write-Output "Launch kit $url/launch | Private decision guide $url/decisions"
        }
        return
    }
    Start-Sleep -Milliseconds 650
}
throw "The preview did not respond. Check state\preview-$Port-error.log."
