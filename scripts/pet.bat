@echo off
rem Purpose: Forward command-line arguments to the Usage Pet remote controller.
setlocal enabledelayedexpansion
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        "%~dp0%%E" pet %*
        set "RC=!errorlevel!"
        endlocal & exit /b !RC!
    )
    if exist "%~dp0..\%%E" (
        "%~dp0..\%%E" pet %*
        set "RC=!errorlevel!"
        endlocal & exit /b !RC!
    )
)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PYTHONPATH=%ROOT%\src;%PYTHONPATH%"
python -m petapp.pet_cli %*
set "RC=!errorlevel!"
endlocal & exit /b !RC!
