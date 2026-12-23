@echo off
rem Actorsmith Studio: runs on One Click Retarget's Python (PySide6).
rem Set STUDIO_PYTHON to use another Python that has PySide6.
setlocal
cd /d "%~dp0"
set "PY=%STUDIO_PYTHON%"
if not defined PY if exist "%STUDIO_OCR%\.venv\Scripts\pythonw.exe" set "PY=%STUDIO_OCR%\.venv\Scripts\pythonw.exe"
if not defined PY if exist "..\OneClickRetargetStandalone\.venv\Scripts\pythonw.exe" set "PY=..\OneClickRetargetStandalone\.venv\Scripts\pythonw.exe"
if not defined PY (
  echo One Click Retarget's Python was not found next to this folder.
  echo Set up OneClickRetargetStandalone first, or set STUDIO_PYTHON.
  pause
  exit /b 1
)
start "" "%PY%" -m studio %*
