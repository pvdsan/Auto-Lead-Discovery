@echo off
REM Windows batch file to run daily scraper
REM Place this in your project root directory

cd /d "%~dp0"
python scripts/daily_scraper.py

REM Optional: add to Windows Task Scheduler with:
REM schtasks /create /tn "Lead Scraper" /tr "%~dp0schedule_daily.bat" /sc daily /st 09:00
