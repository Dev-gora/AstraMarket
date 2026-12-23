@echo off
rem Create .venv and install the core app. Use --dev to add dev tools.
setlocal
cd /d "%~dp0.."
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 'Python 3.11 or newer is required')"
if errorlevel 1 exit /b 1
if not exist .venv (
  python -m venv .venv
  if errorlevel 1 exit /b 1
)
set "VPY=.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
if "%1"=="--dev" (
  "%VPY%" -m pip install -e ".[dev]"
) else if "%1"=="--lock" (
  "%VPY%" -m pip install -e .
  if errorlevel 1 exit /b 1
  "%VPY%" -m pip install -r requirements-core.lock
) else (
  "%VPY%" -m pip install -e .
)
if errorlevel 1 exit /b 1
echo Install done. Run: scripts\run.bat
