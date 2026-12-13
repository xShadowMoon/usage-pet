@echo off
rem Purpose: Install dependencies and register the src/ petapp package in editable mode.
setlocal
chcp 65001 >nul
pushd "%~dp0.."
echo Installing dependencies (PySide6, psutil, tzdata)...
python -m pip install -e .
set "RC=%errorlevel%"
popd
echo.
if not "%RC%"=="0" (
    echo Installation failed with exit code %RC%. Please check Python and network settings.
    pause
    endlocal & exit /b %RC%
)
echo Done! Next run scripts\install-hooks.bat to connect Claude Code.
pause
endlocal & exit /b 0
