@echo off
REM SPDX-License-Identifier: AGPL-3.0-or-later
REM XPlaM 2.0 - Copyright (C) 2026 Ahmad Alelaimat
REM Licensed under the GNU Affero General Public License v3.0 or later.
REM See the LICENSE file for details. This program comes with NO WARRANTY.
rem  XPlaM - first run creates a private Python environment, then starts the app.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up XPlaM for the first time. This takes a few minutes...
  py -3 -m venv .venv || python -m venv .venv
  if errorlevel 1 ( echo Python 3.10 or newer is required: https://www.python.org/downloads/ & pause & exit /b 1 )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 ( echo Installing the requirements failed. & pause & exit /b 1 )
)
start "" ".venv\Scripts\pythonw.exe" -m xplam_app
