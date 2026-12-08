@echo off
rem Purpose: Forward command-line arguments to the Usage Pet remote controller.
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        cd /d "%~dp0"
        "%~dp0%%E" pet %*
        exit /b %errorlevel%
    )
    if exist "%~dp0..\%%E" (
        cd /d "%~dp0.."
        "%~dp0..\%%E" pet %*
        exit /b %errorlevel%
    )
)
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
python -m petapp.pet_cli %*
