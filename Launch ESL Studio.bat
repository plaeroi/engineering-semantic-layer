@echo off
setlocal
pushd "%~dp0" >nul

title ESL Engineering Studio

where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 'uv' was not found on PATH.
    echo Please install uv and run "Setup ESL Studio.bat" first.
    pause
    popd
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found.
    echo Please run "Setup ESL Studio.bat" first.
    pause
    popd
    exit /b 1
)

if not exist "studio\dist\index.html" (
    if not exist "studio\node_modules" (
        echo [ERROR] Studio frontend is not built or installed.
        echo Please run "Setup ESL Studio.bat" first.
        pause
        popd
        exit /b 1
    )
)

uv run --no-sync esl-studio
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] ESL Engineering Studio exited with code %EXIT_CODE%.
    echo Check diagnostic log at "%LOCALAPPDATA%\ESL-Studio\studio.log".
    pause
)

popd
exit /b %EXIT_CODE%
