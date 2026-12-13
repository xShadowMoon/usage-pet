@echo off
rem Purpose: Relay a permission request to Usage Pet (Windows) and return the user decision.
rem Usage: claude-pet-ask.cmd [port] [timeout_sec]
rem If Usage Pet is not running or times out, prints nothing so Claude Code prompts normally.
setlocal
set "PORT=%~1"
if "%PORT%"=="" set "PORT=47828"
set "WAIT=%~2"
if "%WAIT%"=="" set "WAIT=600"
curl -s -m %WAIT% --noproxy 127.0.0.1 -X POST -H "Content-Type: application/json" --data-binary @- "http://127.0.0.1:%PORT%/permission"
endlocal
exit /b 0
