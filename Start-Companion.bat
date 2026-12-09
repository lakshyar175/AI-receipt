@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto pythonfallback
py -3.12 -c "import tkinter" >nul 2>nul
if errorlevel 1 goto pyfallback
py -3.12 VsD4wBCS2ykZeso-iEL6sSG2LpdlY-jgolguBDkR2Qs
goto done
:pyfallback
py -3 integration\companion.py
goto done
:pythonfallback
python integration\companion.py
:done
if errorlevel 1 pause
