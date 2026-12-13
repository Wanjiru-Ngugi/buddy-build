@echo off
rem Runs flaky-detector through the virtual environment's Python.
rem Uses .venv in this folder, or in the repo root above it.
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" -m flaky_detector %*
  exit /b
)
if exist "%~dp0..\.venv\Scripts\python.exe" (
  "%~dp0..\.venv\Scripts\python.exe" -m flaky_detector %*
  exit /b
)
echo No .venv found. See README.md, "Set up and run". 1>&2
exit /b 1
