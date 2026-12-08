@echo off
rem Purpose: Remove only the Claude Code integration added by Usage Pet.
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        cd /d "%~dp0"
        "%~dp0%%E" remove-hooks %*
        pause
        exit /b %errorlevel%
    )
    if exist "%~dp0..\%%E" (
        cd /d "%~dp0.."
        "%~dp0..\%%E" remove-hooks %*
        pause
        exit /b %errorlevel%
    )
)
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
python -m petapp.install_hooks --remove %*
pause
