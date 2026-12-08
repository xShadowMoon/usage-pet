@echo off
rem Purpose: Install the Usage Pet hooks and status line for Claude Code.
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        cd /d "%~dp0"
        "%~dp0%%E" install-hooks %*
        pause
        exit /b %errorlevel%
    )
    if exist "%~dp0..\%%E" (
        cd /d "%~dp0.."
        "%~dp0..\%%E" install-hooks %*
        pause
        exit /b %errorlevel%
    )
)
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
python -m petapp.install_hooks %*
pause
