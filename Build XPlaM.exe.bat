@echo off
REM SPDX-License-Identifier: AGPL-3.0-or-later
REM XPlaM 2.0 - Copyright (C) 2026 Ahmad Alelaimat
REM Licensed under the GNU Affero General Public License v3.0 or later.
REM See the LICENSE file for details. This program comes with NO WARRANTY.
rem  Builds a stand-alone Windows app in dist\XPlaM (no Python needed on the target PC).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" ( py -3 -m venv .venv || python -m venv .venv )
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --name XPlaM ^
  --icon xplam_app\assets\xplam.ico --version-file file_version_info.txt ^
  --add-data "xplam_app\assets;xplam_app\assets" ^
  --add-data "examples;examples" ^
  --collect-all pm4py --collect-submodules xplam_explain ^
  --hidden-import yaml --hidden-import lxml.etree ^
  xplam_launcher.py
if errorlevel 1 (
  echo.
  echo The build failed. See the messages above.
  pause
  exit /b 1
)

rem  Licence and notice files next to XPlaM.exe (required by the AGPL and LGPL)
copy /Y "LICENSE" "dist\XPlaM\LICENSE.txt" >nul
copy /Y "THIRD_PARTY_NOTICES.md" "dist\XPlaM\THIRD_PARTY_NOTICES.md" >nul
copy /Y "README.md" "dist\XPlaM\README.md" >nul
xcopy /E /I /Y /Q "licenses" "dist\XPlaM\licenses" >nul
if not exist "dist\XPlaM\LICENSE.txt" (
  echo.
  echo Warning: the licence files could not be copied to dist\XPlaM.
)
echo.
echo Done. Run dist\XPlaM\XPlaM.exe  (copy the whole dist\XPlaM folder to share it).
pause
