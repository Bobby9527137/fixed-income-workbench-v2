@echo off
rem Fixed Income Workbench V2 - Windows launcher (ASCII only: cmd.exe codepage safety)
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  py -3.11 --version >nul 2>nul
  if not errorlevel 1 set "PY=py -3.11"
)
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python 3.10+ was not found. Please install Python and try again.
  pause
  exit /b 1
)

%PY% start.py %*
if errorlevel 1 pause
endlocal
