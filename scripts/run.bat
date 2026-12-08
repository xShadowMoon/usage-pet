@echo off
rem Purpose: Start Usage Pet in the background without a console window.
for %%E in (usage-pet.exe claude-pet.exe) do (
    if exist "%~dp0%%E" (
        cd /d "%~dp0"
        start "" "%~dp0%%E" %*
        exit /b 0
    )
    if exist "%~dp0..\%%E" (
        cd /d "%~dp0.."
        start "" "%~dp0..\%%E" %*
        exit /b 0
    )
)
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
start "" pythonw -m petapp %*
