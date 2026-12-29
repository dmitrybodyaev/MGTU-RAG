@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "POWERSHELL_TELEMETRY_OPTOUT=1"
set "DOTNET_CLI_TELEMETRY_OPTOUT=1"
set "PYTHONUTF8=1"
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_NO_CLOUD=1"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Local Python environment not found.
  pause
  exit /b 2
)
"%PY%" -X utf8 -B "%~dp0tester_app.py" %*
set "RESULT=%errorlevel%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%