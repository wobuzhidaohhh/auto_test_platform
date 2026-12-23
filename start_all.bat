@echo off
chcp 65001 >nul
setlocal
cd /d D:\auto-test-platform

echo ==========================================================
echo   auto-test-platform  -  START ALL  (MySQL + backend + frontend)
echo ==========================================================
echo.

rem ---------- 0) 清理残留：杀掉所有旧的 uvicorn / streamlit 进程 ----------
echo [0/3] Cleaning old backend/frontend processes ...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'uvicorn|streamlit' } | ForEach-Object { Write-Host ('   kill PID ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" 
timeout /t 2 >nul

rem ---------- 1) MySQL ----------
netstat -ano | findstr ":3306 " | findstr LISTENING >nul
if errorlevel 1 (
  echo [1/3] Starting MySQL ^(phpStudy^) ...
  if exist "D:\phpstudy_pro\Extensions\MySQL8.0.12\bin\mysqld.exe" (
    start "" /min "D:\phpstudy_pro\Extensions\MySQL8.0.12\bin\mysqld.exe" --defaults-file="D:\phpstudy_pro\Extensions\MySQL8.0.12\my.ini"
    timeout /t 8 >nul
  ) else (
    echo    !! MySQL not found - please start it in phpStudy panel
  )
) else (
  echo [1/3] MySQL already running.
)
netstat -ano | findstr ":3306 " | findstr LISTENING >nul
if errorlevel 1 ( echo    MySQL: NOT RUNNING ^(!!^) ) else ( echo    MySQL: OK )

rem ---------- 2) backend ----------
echo [2/3] Starting backend on 127.0.0.1:8000 ...
start "auto-test-backend" /min python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { if((Invoke-WebRequest 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200){ Write-Host '    backend: OK'; exit 0 } } catch {}; Start-Sleep 1 }; Write-Host '    backend: FAILED  (see D:\auto-test-platform\backend.log)'; exit 1"

rem ---------- 3) frontend ----------
echo [3/3] Starting frontend on 127.0.0.1:8501 ...
start "auto-test-frontend" /min python -m streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true
powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ try { if((Invoke-WebRequest 'http://127.0.0.1:8501' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200){ Write-Host '    frontend: OK'; exit 0 } } catch {}; Start-Sleep 1 }; Write-Host '    frontend: FAILED  (see D:\auto-test-platform\frontend.log)'; exit 1"

echo.
echo ----------------------------------------------------------
echo  All set. Opening browser ...
echo  URL: http://127.0.0.1:8501/?page=ai
echo  Keep the two minimized windows open (backend / frontend).
echo ----------------------------------------------------------
start "" "http://127.0.0.1:8501/?page=ai"
echo.
pause
