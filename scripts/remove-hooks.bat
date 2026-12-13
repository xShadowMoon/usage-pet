@echo off
rem Purpose: Remove only the Claude Code integration added by Usage Pet.
setlocal enabledelayedexpansion
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        "%~dp0%%E" remove-hooks %*
        set "RC=!errorlevel!"
        pause
        endlocal & exit /b !RC!
    )
    if exist "%~dp0..\%%E" (
        "%~dp0..\%%E" remove-hooks %*
        set "RC=!errorlevel!"
        pause
        endlocal & exit /b !RC!
    )
)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PYTHONPATH=%ROOT%\src;%PYTHONPATH%"
python -m petapp.install_hooks --remove %*
set "RC=!errorlevel!"
pause
endlocal & exit /b !RC!
