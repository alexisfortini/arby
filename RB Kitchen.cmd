@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start-rb.ps1"
if errorlevel 1 (
    echo The preview did not start. Check the message above.
    pause
    exit /b 1
)
if /i "%~1"=="launch" (
    start "" "http://localhost:5005/launch"
) else (
    start "" "http://localhost:5005/"
)
endlocal
