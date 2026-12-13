@echo off
rem Purpose: Install the Usage Pet hooks and status line for Claude Code.
setlocal enabledelayedexpansion
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        "%~dp0%%E" install-hooks %*
        set "RC=!errorlevel!"
        pause
        endlocal & exit /b !RC!
    )
    if exist "%~dp0..\%%E" (
        "%~dp0..\%%E" install-hooks %*
        set "RC=!errorlevel!"
        pause
        endlocal & exit /b !RC!
    )
)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PYTHONPATH=%ROOT%\src;%PYTHONPATH%"
python -m petapp.install_hooks %*
set "RC=!errorlevel!"
pause
endlocal & exit /b !RC!
