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
echo Fixed 13-topic regression; same calibrated CPU vector for both searches.
echo No Qwen, no cloud, no gold access during retrieval.
"%PY%" -X utf8 -B "%~dp0diagnostics\retrieval_regression_13.py"
if errorlevel 1 (
    echo Retrieval failed; no gold scoring.
    pause
    exit /b 2
)
"%PY%" -X utf8 -B "%~dp0diagnostics\score_regression_13.py"
if errorlevel 1 (
    echo Scoring failed. Inspect diagnostics.
    pause
    exit /b 2
)
echo.
echo Finished. Result: diagnostics\retrieval_regression_13_scored.json
pause