@echo off
setlocal
pushd "%~dp0" >nul

title Stop ESL Engineering Studio

where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 'uv' was not found on PATH.
    pause
    popd
    exit /b 1
)

uv run --no-sync esl-studio --stop
set "EXIT_CODE=%ERRORLEVEL%"

popd
exit /b %EXIT_CODE%
