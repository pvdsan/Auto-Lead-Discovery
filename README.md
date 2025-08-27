## Auto Lead Discovery - Google Maps Scraper

This tool scrapes local business leads from Google Maps using browser automation, flags website presence, and exports CSV for outreach.

### Features
- Browser-based scraping (no API required)
- Query by business category and city (e.g., plumber in Austin, TX)
- Extracts phone numbers with multiple detection methods
- Detects website presence and classifies weak sites (Facebook, Yelp, etc.)
- Automatic deduplication by website + phone
- Interactive web UI and command-line interface

### Requirements
- Python 3.9+
- Chrome browser (for Selenium automation)

Install dependencies:

```bash
pip install -r requirements.txt
```


### Quick Start - Web UI (Recommended)

Run the interactive web interface:

```bash
streamlit run app/leads_app.py
```

1. Enter business category (e.g., "plumber", "dentist", "pizza")
2. Enter city/area (e.g., "Austin, TX", "San Francisco, CA")
3. Set max results (default 60)
4. Click "Run Scrape"
5. Preview results and download CSV

### Command Line Usage

Direct scraping via CLI:

```bash
python scripts/maps_scrape.py --category plumber --city "Austin, TX" --max-results 60 --output leads_scraped.csv
```

Flags:
- `--category` (required): business type to search for
- `--city` (required): target city/area
- `--max-results`: maximum listings to collect (default 50)
- `--output`: CSV output file (default "leads_scraped.csv")
- `--headful`: show browser window (default headless)
- `--scroll-steps`: scroll iterations to load more results (default 30)

### Output CSV Columns
- `name`: business name
- `address`: full address
- `phone`: phone number (extracted with multiple methods)
- `website`: business website (cleaned, excludes Maps/social links)
- `presence`: website classification (no_website|weak_website|has_website)
- `google_maps_url`: direct Google Maps link
- `rating`: star rating
- `reviews_label`: review count text

### Daily Automation

Set up daily automated scraping for multiple cities:

```bash
# First run creates default config
python scripts/daily_scraper.py

# Edit the config file
notepad config/daily_config.json

# Run manually
python scripts/daily_scraper.py

# Export existing data only
python scripts/daily_scraper.py --export-only
```

**Schedule daily runs:**

Windows (Task Scheduler):
```cmd
schtasks /create /tn "Lead Scraper" /tr "C:\path\to\schedule_daily.bat" /sc daily /st 09:00
```

Linux/Mac (crontab):
```bash
# Edit crontab
crontab -e

# Add line to run daily at 9 AM
0 9 * * * /path/to/your/project/schedule_daily.sh
```

**Features:**
- SQLite database for persistent storage
- Automatic deduplication across runs
- Tracks first_seen and last_seen dates
- Exports to CSV files (all leads + no-website only)
- Configurable cities, categories, and targets

### Notes
- Automated scraping may be against Google's Terms of Service; use responsibly
- Chrome browser required for Selenium automation
- Results are automatically deduplicated by website + phone combination

