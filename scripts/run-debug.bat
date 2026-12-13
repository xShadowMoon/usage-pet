@echo off
rem Purpose: Start Usage Pet with a visible console for troubleshooting.
setlocal enabledelayedexpansion
chcp 65001 >nul
for %%E in (usage-pet-cli.exe claude-pet-cli.exe) do (
    if exist "%~dp0%%E" (
        pushd "%~dp0"
        "%~dp0%%E" run %*
        set "RC=!errorlevel!"
        popd
        pause
        endlocal & exit /b !RC!
    )
    if exist "%~dp0..\%%E" (
        pushd "%~dp0.."
        "%~dp0..\%%E" run %*
        set "RC=!errorlevel!"
        popd
        pause
        endlocal & exit /b !RC!
    )
)
pushd "%~dp0.."
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
python -m petapp %*
set "RC=!errorlevel!"
popd
pause
endlocal & exit /b !RC!
