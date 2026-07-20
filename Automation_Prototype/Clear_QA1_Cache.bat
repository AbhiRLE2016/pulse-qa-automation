@echo off
REM ========================================================================
REM   One-click QA1 cache clear
REM ========================================================================
REM   Double-click this file to wipe the full QA1 mcp-client cards cache.
REM   Runs ~1,188 invalidate calls (36 apps x 11 cardTypes x 3 name variants)
REM   and shows before/after entry counts.
REM
REM   Need a different env? Run from a terminal instead:
REM     python clear_qa1_cache.py --env qa2
REM     python clear_qa1_cache.py --env prod
REM ========================================================================

setlocal
cd /d "%~dp0"

echo.
echo ======================================================================
echo   CLEAR QA1 CACHE
echo ======================================================================
echo.
set /p ANSWER="About to wipe the QA1 cards cache. Type Y then Enter to continue: "
if /i not "%ANSWER%"=="Y" (
    echo Cancelled.
    pause
    exit /b 0
)

echo.
python clear_qa1_cache.py --env qa1
set EXITCODE=%ERRORLEVEL%

echo.
if %EXITCODE% EQU 0 (
    echo Done.
) else (
    echo Script exited with code %EXITCODE%.
)
echo.
pause
