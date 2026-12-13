@echo off
setlocal
cd /d "C:\Data\rank4_studio"

set PORT=8765
set URL=http://127.0.0.1:%PORT%/#/play
set HEALTH_URL=http://127.0.0.1:%PORT%/api/settings
set PY_CMD=

python -c "import numpy" >nul 2>nul
if %errorlevel%==0 set "PY_CMD=python"

if not defined PY_CMD (
    py -3 -c "import numpy" >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [ERROR] Python with numpy was not found in PATH.
    pause
    exit /b 1
)

echo [Rank4 Studio] Checking for stale server on port %PORT% ...
powershell -NoProfile -Command "$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*rank4_studio*server.py*' }; foreach($p in $procs){ Write-Host ('[Rank4 Studio] Stopping stale server PID ' + $p.ProcessId); Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }; if($procs){ Start-Sleep -Milliseconds 500 }"

echo [Rank4 Studio] Starting server on %URL% ...
echo [Rank4 Studio] Waiting for server readiness before opening Chrome...
echo [Rank4 Studio] Press Ctrl+C or close this window to stop.
echo.

start "" /b powershell -NoProfile -Command "Start-Sleep -Milliseconds 600; $u='%HEALTH_URL%'; for($i=0;$i -lt 30;$i++){ try{ $r=Invoke-WebRequest -UseBasicParsing -Uri $u -TimeoutSec 1; if($r.StatusCode -eq 200){ Start-Process chrome '%URL%' -ErrorAction SilentlyContinue; if(-not $?){ Start-Process '%URL%' }; break } } catch {}; Start-Sleep -Milliseconds 500 }"
%PY_CMD% "C:\Data\rank4_studio\server.py" --port %PORT%

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Server exited with code %errorlevel%.
    pause
)
