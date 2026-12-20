@echo off
setlocal
pushd "%~dp0" >nul

title Setup ESL Engineering Studio

echo ============================================================
echo   ENGINEERING SEMANTIC LAYER - Studio First-Time Setup
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on PATH.
    goto :fail
)
echo [OK] Python detected

where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] uv package manager was not found on PATH.
    goto :fail
)
echo [OK] uv detected

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js was not found on PATH.
    goto :fail
)
echo [OK] Node.js detected

where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] npm was not found on PATH.
    goto :fail
)
echo [OK] npm detected

echo.
echo [1/3] Installing Python and Studio dependencies using uv.lock...
uv sync --extra studio --dev --frozen
if errorlevel 1 (
    echo [ERROR] uv sync failed.
    goto :fail
)

echo.
echo [2/3] Installing Studio frontend packages...
pushd "studio" >nul
if exist "package-lock.json" (
    call npm ci
) else (
    call npm install
)
if errorlevel 1 (
    popd
    echo [ERROR] npm install failed.
    goto :fail
)

echo.
echo [3/3] Building Studio production frontend...
call npm run build
if errorlevel 1 (
    popd
    echo [ERROR] Frontend production build failed.
    goto :fail
)
popd

echo.
echo ============================================================
echo   [OK] SETUP COMPLETE
echo   Double-click "Launch ESL Studio.bat" to start the app.
echo ============================================================
pause
popd
exit /b 0

:fail
echo.
echo Setup failed. Please resolve the error above and retry.
pause
popd
exit /b 1
