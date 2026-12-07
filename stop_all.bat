@echo off
rem ============================================================
rem  Stop backend(8000) + frontend(8501).
rem  MySQL is managed by phpStudy panel - not touched here.
rem ============================================================
chcp 65001 >nul

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do (
    echo Stopping backend  PID %%a
    taskkill /PID %%a /F >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8501 " ^| findstr "LISTENING"') do (
    echo Stopping frontend PID %%a
    taskkill /PID %%a /F >nul 2>&1
)
echo Stopped. (MySQL: stop it from phpStudy panel if needed.)
timeout /t 3 >nul
