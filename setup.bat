@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel%==0 (
  py -3 builder\onboard.py %*
  exit /b %errorlevel%
)
where python >nul 2>&1
if %errorlevel%==0 (
  python builder\onboard.py %*
  exit /b %errorlevel%
)
echo CodeSwarm Studio needs Python 3.
echo Install it from https://www.python.org/downloads/ and run setup.bat again.
pause
exit /b 1
