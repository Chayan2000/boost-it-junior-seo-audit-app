@echo off
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo ERROR: Could not start the app.
    echo Make sure Python is installed and run:  pip install -r requirements.txt
    pause
)
