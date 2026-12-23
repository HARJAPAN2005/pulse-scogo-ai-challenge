@echo off
setlocal
cd /d "%~dp0"
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "PATH=%ProgramFiles%\Tesseract-OCR;%PATH%"
where tesseract >nul 2>&1
if errorlevel 1 (
 echo Tesseract is missing. See WINDOWS.md.
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 echo Complete the environment setup in WINDOWS.md first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" browser.py
if errorlevel 1 pause
