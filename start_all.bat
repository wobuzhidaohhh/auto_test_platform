@echo off
rem ============================================================
rem  Start ALL: MySQL (if down) + backend(8000) + frontend(8501)
rem  Double-click to run. Keep the two minimized windows open.
rem ============================================================
chcp 65001 >nul
cd /d D:\auto-test-platform

rem --- 1) MySQL -------------------------------------------------
netstat -ano | findstr ":3306 " | findstr LISTENING >nul
if errorlevel 1 (
  echo [1/3] Starting MySQL ^(phpStudy^)...
  if exist "D:\phpstudy_pro\Extensions\MySQL8.0.12\bin\mysqld.exe" (
    start "" /min "D:\phpstudy_pro\Extensions\MySQL8.0.12\bin\mysqld.exe" --defaults-file="D:\phpstudy_pro\Extensions\MySQL8.0.12\my.ini"
    timeout /t 8 >nul
  ) else (
    echo     MySQL not found at phpStudy path - please start it from phpStudy panel.
  )
) else (
  echo [1/3] MySQL already running.
)

rem --- 2) backend -----------------------------------------------
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>&1
echo [2/3] Starting backend  http://127.0.0.1:8000 ...
start "auto-test-backend" /min python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

rem --- 3) frontend ----------------------------------------------
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8501 " ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>&1
echo [3/3] Starting frontend http://127.0.0.1:8501 ...
start "auto-test-frontend" /min python -m streamlit run frontend/app.py --server.port 8501 --server.headless true

echo.
echo Done. Open: http://127.0.0.1:8501/?page=ai
echo Keep the two minimized windows (backend / frontend) open.
timeout /t 5 >nul
