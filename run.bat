@echo off
title Lost Person Identification System
echo ========================================
echo  Lost Person Identification System
echo ========================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python is not installed or not in PATH!
    echo Please install Python 3.7 or higher
    pause
    exit /b 1
)

:: Create necessary directories
if not exist "static\uploads" mkdir "static\uploads"
if not exist "templates" mkdir "templates"

:: Install dependencies
echo 📦 Installing dependencies...
pip install -r requirements.txt 2>nul
if errorlevel 1 (
    echo ⚠️  Could not install from requirements.txt
    echo Installing individually...
    pip install flask flask-sqlalchemy Pillow imagehash werkzeug
)

:: Reset database
echo.
echo 🗃️  Setting up database...
python reset_db.py

:: Start application
echo.
echo 🚀 Starting application...
echo.
echo 🌐 Open in browser: http://127.0.0.1:5000
echo 📍 Press Ctrl+C to stop
echo ========================================
echo.

python app.py

pause