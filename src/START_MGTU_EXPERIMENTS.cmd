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
    echo The existing V6 Python environment was not found.
    echo Install Python with NumPy and edit this launcher's PY path.
    pause
    exit /b 2
)
if not "%~1"=="" goto cli
:menu
echo.
echo MGTU RAG - exact Dot V12 / owner-local
echo 1. Direct source-bound routes, no Qwen needed
echo 2. Chat: V12 baseline (requires exact registered GGUF)
echo 3. Chat: expanded full corpus (experimental, requires calibration)
echo 4. Check local readiness and model hashes
echo 5. Verify baseline and ACL
echo 6. Verify full expanded index
echo 7. Offline retrieval demo (exact pinned query, no Qwen)
echo 8. Direct-route canaries
echo 9. Chat: V12 Literal-proof experiment (strict validator unchanged)
echo 10. Chat: expanded CPU-calibrated + Literal-proof (diagnostic, not default)
echo 0. Exit
set /p option=Select: 
if "%option%"=="0" exit /b 0
if "%option%"=="1" "%PY%" -X utf8 -B "%~dp0launch.py" direct
if "%option%"=="2" "%PY%" -X utf8 -B "%~dp0launch.py" chat
if "%option%"=="3" "%PY%" -X utf8 -B "%~dp0launch.py" chat --expanded
if "%option%"=="4" "%PY%" -X utf8 -B "%~dp0launch.py" doctor
if "%option%"=="5" "%PY%" -X utf8 -B "%~dp0launch.py" check
if "%option%"=="6" "%PY%" -X utf8 -B "%~dp0launch.py" expanded-check
if "%option%"=="7" "%PY%" -X utf8 -B "%~dp0launch.py" demo
if "%option%"=="8" "%PY%" -X utf8 -B "%~dp0launch.py" direct-test
if "%option%"=="9" "%PY%" -X utf8 -B "%~dp0proof_experiment.py" chat
if "%option%"=="10" "%PY%" -X utf8 -B "%~dp0proof_experiment.py" chat --expanded
goto menu
:cli
"%PY%" -X utf8 -B "%~dp0launch.py" %*
exit /b %errorlevel%
