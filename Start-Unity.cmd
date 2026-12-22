@echo off
rem Lichttest twin: replay of the Python model. Not connected to a PLC.
cd /d "%~dp0"
if not exist "LocalDemo\Lichttest.exe" (
  echo LocalDemo\Lichttest.exe is missing. Build it in Unity with Twin, Build Windows demo.
  pause
  exit /b 1
)
start "" /D "%CD%\LocalDemo" "%CD%\LocalDemo\Lichttest.exe" -screen-fullscreen 0 -screen-width 1280 -screen-height 720
