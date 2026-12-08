@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m pip install -r requirements-optional.txt
) else (
  python -m pip install -r requirements-optional.txt
)
echo.
echo If installation completed successfully, run run_streamlit.bat
pause
