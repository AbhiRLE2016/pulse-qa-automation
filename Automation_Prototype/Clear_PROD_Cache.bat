@echo off
setlocal
cd /d "%~dp0"
echo.
echo ======================================================================
echo   *** CLEAR PROD CACHE ***
echo ======================================================================
echo   Heads up: this wipes the PRODUCTION cards cache.
echo   The cache will rebuild on next request but expect a brief perf hit.
echo.
set /p ANSWER="Type YES (uppercase, exact) to proceed: "
if not "%ANSWER%"=="YES" ( echo Cancelled. & pause & exit /b 0 )
echo.
python clear_qa1_cache.py --env prod
echo.
pause
