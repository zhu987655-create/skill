@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Update embedded-firmware-style for Codex
where.exe python.exe >nul 2>nul
if errorlevel 1 (
  py.exe -3 -X utf8 -B "%~dp0tools\manage_skill.py" apply
) else (
  python.exe -X utf8 -B "%~dp0tools\manage_skill.py" apply
)
set "result=%errorlevel%"
if not "%result%"=="0" echo Check the message above. This tool needs Python 3.9+ and the complete tools folder.
if /i not "%~1"=="--no-pause" pause
exit /b %result%
