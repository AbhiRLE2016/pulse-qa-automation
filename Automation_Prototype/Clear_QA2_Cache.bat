@echo off
setlocal
cd /d "%~dp0"
echo.
echo ======================================================================
echo   CLEAR QA2 CACHE
echo ======================================================================
echo.
set /p ANSWER="About to wipe the QA2 cards cache. Type Y then Enter to continue: "
if /i not "%ANSWER%"=="Y" ( echo Cancelled. & pause & exit /b 0 )
echo.
python clear_qa1_cache.py --env qa2
echo.
pause
