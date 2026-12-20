@echo off
setlocal
pushd "%~dp0" >nul

title Create ESL Engineering Studio Desktop Shortcut

set "REPO_DIR=%~dp0"
set "TARGET_BAT=%REPO_DIR%Launch ESL Studio.bat"
set "ICON_PATH=%REPO_DIR%assets\ESL.ico"

if not exist "%TARGET_BAT%" (
    echo [ERROR] Could not find "%TARGET_BAT%".
    pause
    popd
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ws = New-Object -ComObject WScript.Shell; " ^
    "$desktop = [Environment]::GetFolderPath('Desktop'); " ^
    "$lnkPath = Join-Path $desktop 'ESL Engineering Studio.lnk'; " ^
    "$sc = $ws.CreateShortcut($lnkPath); " ^
    "$sc.TargetPath = '%TARGET_BAT%'; " ^
    "$sc.WorkingDirectory = '%REPO_DIR%'; " ^
    "$sc.IconLocation = '%ICON_PATH%'; " ^
    "$sc.Description = 'Launch ESL Engineering Studio'; " ^
    "$sc.Save(); " ^
    "Write-Host '[OK] Created desktop shortcut:' $lnkPath"

if errorlevel 1 (
    echo [ERROR] Failed to create desktop shortcut.
    pause
    popd
    exit /b 1
)

echo.
pause
popd
exit /b 0
