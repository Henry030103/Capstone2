@echo off
rem Stage 11 daily job: refresh the five evaluated stocks, score and record forecasts.
rem Run by Windows Task Scheduler ("Capstone2 daily forecasts"); safe to run by hand.
cd /d "%~dp0.."
if not exist "data\logs" mkdir "data\logs"
".venv\Scripts\python.exe" -m src.daily_job >> "data\logs\daily_job.out" 2>&1
