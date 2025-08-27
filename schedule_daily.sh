#!/bin/bash
# Unix/Linux shell script to run daily scraper
# Place this in your project root directory

cd "$(dirname "$0")"
python3 scripts/daily_scraper.py

# Optional: add to crontab with:
# 0 9 * * * /path/to/your/project/schedule_daily.sh
