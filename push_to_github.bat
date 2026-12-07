@echo off
rem ============================================================
rem  Push this project to GitHub (or Gitee).
rem  Usage:   push_to_github.bat https://github.com/<you>/auto-test-platform.git
rem  Run it in a terminal (not double-click) so the first-time
rem  login window can pop up.
rem ============================================================
chcp 65001 >nul
set REPO=%1
if "%REPO%"=="" (
  echo Usage: push_to_github.bat ^<repo-url^>
  echo   e.g. push_to_github.bat https://github.com/xinqi/auto-test-platform.git
  pause
  exit /b 1
)
cd /d D:\auto-test-platform
set PATH=D:\git\Git\cmd;%PATH%

git remote remove origin 2>nul
git remote add origin %REPO%
echo Remote origin = %REPO%
echo.
git push -u origin main
echo.
echo Done. Open the repo page to confirm: %REPO%
pause
