@echo off
rem Lichttest twin: replay of the Python model. Not connected to a PLC.
cd /d "%~dp0"
if not exist "LocalDemo\Lichttest.exe" (
  echo LocalDemo\Lichttest.exe is missing. Extract Lichttest-Twin-Windows.zip from the Releases page into LocalDemo,
  echo or build it in Unity with Twin, Build Windows demo.
  pause
  exit /b 1
)
start "" /D "%CD%\LocalDemo" "%CD%\LocalDemo\Lichttest.exe" -screen-fullscreen 0
