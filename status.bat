@echo off
chcp 65001 >nul
echo ==========================================================
echo   auto-test-platform  -  STATUS
echo ==========================================================
echo.

echo [MySQL  3306]
netstat -ano | findstr ":3306 " | findstr LISTENING && echo    MySQL: OK || echo    MySQL: DOWN
echo.
echo [backend 8000]
powershell -NoProfile -Command "try { $r=Invoke-WebRequest 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 3; Write-Host ('    backend: OK  ' + $r.Content) } catch { Write-Host '    backend: DOWN' }"
echo.
echo [frontend 8501]
powershell -NoProfile -Command "try { $r=Invoke-WebRequest 'http://127.0.0.1:8501' -UseBasicParsing -TimeoutSec 3; Write-Host ('    frontend: OK  HTTP ' + $r.StatusCode) } catch { Write-Host '    frontend: DOWN' }"
echo.
echo [running python processes]
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'uvicorn|streamlit' } | ForEach-Object { Write-Host ('    PID ' + $_.ProcessId + '  ' + ($_.CommandLine -replace '.*(-m |run )','')) }"
echo.
pause
