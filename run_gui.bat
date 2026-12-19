@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Z9_Toolkit_GUI.ps1"
if errorlevel 1 pause
