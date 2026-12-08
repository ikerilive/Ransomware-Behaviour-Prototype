@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m streamlit run streamlit_dashboard.py
) else (
  python -m streamlit run streamlit_dashboard.py
)
if errorlevel 1 (
  echo.
  echo Run install_optional_dashboard.bat first.
  pause
)
