@echo off
rem Start the app with Python from .venv when it exists.
setlocal
cd /d "%~dp0.."
if exist .venv\Scripts\python.exe (
  set "VPY=.venv\Scripts\python.exe"
) else (
  set "VPY=python"
)
"%VPY%" -m app %*
