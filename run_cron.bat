@echo off
REM Batch wrapper script for Windows Task Scheduler
cd /d "%~dp0"
python cron_daily.py >> logs\cron_output.log 2>&1
