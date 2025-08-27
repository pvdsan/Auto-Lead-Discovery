#!/usr/bin/env python3
"""
Daily lead scraper that runs for multiple cities and maintains a persistent database.
"""

import os
import csv
import json
import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Set
import argparse

# Add project root to path for imports
import sys
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.maps_scrape import scrape_rows, classify_presence


def create_database(db_path: str) -> None:
    """Create SQLite database with leads table if it doesn't exist"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hash_key TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            address TEXT,
            phone TEXT,
            website TEXT,
            presence TEXT,
            google_maps_url TEXT,
            rating TEXT,
            reviews_label TEXT,
            category TEXT,
            city TEXT,
            first_seen DATE,
            last_seen DATE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_hash_key ON leads(hash_key);
    ''')
    
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_presence ON leads(presence);
    ''')
    
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_city_category ON leads(city, category);
    ''')
    
    conn.commit()
    conn.close()


def generate_hash_key(row: Dict) -> str:
    """Generate unique hash for deduplication"""
    # Use normalized name + phone + address for uniqueness
    name = (row.get('name') or '').lower().strip()
    phone = (row.get('phone') or '').strip()
    address = (row.get('address') or '').lower().strip()
    
    # Create a unique string and hash it
    unique_str = f"{name}|{phone}|{address}"
    return hashlib.md5(unique_str.encode()).hexdigest()


def load_existing_hashes(db_path: str) -> Set[str]:
    """Load existing hash keys from database"""
    if not os.path.exists(db_path):
        return set()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT hash_key FROM leads")
    hashes = {row[0] for row in cursor.fetchall()}
    conn.close()
    return hashes


def insert_new_leads(db_path: str, new_rows: List[Dict], category: str, city: str) -> int:
    """Insert new unique leads into database"""
    if not new_rows:
        return 0
    
    existing_hashes = load_existing_hashes(db_path)
    today = datetime.now().date().isoformat()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    inserted_count = 0
    updated_count = 0
    
    for row in new_rows:
        hash_key = generate_hash_key(row)
        
        if hash_key in existing_hashes:
            # Update last_seen date for existing entry
            cursor.execute("""
                UPDATE leads 
                SET last_seen = ?, category = ?, city = ?
                WHERE hash_key = ?
            """, (today, category, city, hash_key))
            updated_count += 1
        else:
            # Insert new entry
            cursor.execute("""
                INSERT INTO leads (
                    hash_key, name, address, phone, website, presence,
                    google_maps_url, rating, reviews_label, category, city,
                    first_seen, last_seen
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                hash_key,
                row.get('name', ''),
                row.get('address', ''),
                row.get('phone', ''),
                row.get('website', ''),
                row.get('presence', ''),
                row.get('google_maps_url', ''),
                row.get('rating', ''),
                row.get('reviews_label', ''),
                category,
                city,
                today,
                today
            ))
            inserted_count += 1
    
    conn.commit()
    conn.close()
    
    print(f"  → Inserted {inserted_count} new leads, updated {updated_count} existing")
    return inserted_count


def export_to_csv(db_path: str, csv_path: str, presence_filter: str = None) -> None:
    """Export database to CSV"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    query = "SELECT * FROM leads"
    params = []
    
    if presence_filter:
        query += " WHERE presence = ?"
        params.append(presence_filter)
    
    query += " ORDER BY first_seen DESC, name"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    
    # Get column names
    column_names = [description[0] for description in cursor.description]
    
    # Write to CSV
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(column_names)
        writer.writerows(rows)
    
    conn.close()
    print(f"Exported {len(rows)} records to {csv_path}")


def load_config(config_path: str) -> Dict:
    """Load configuration from JSON file"""
    if not os.path.exists(config_path):
        # Create default config
        default_config = {
            "categories": ["plumber", "electrician", "hvac"],
            "cities": ["Austin, TX", "Dallas, TX", "Houston, TX"],
            "max_no_website": 20,
            "headless": True,
            "scroll_steps": 30,
            "database_path": "data/leads.db",
            "export_csv": "data/all_leads.csv",
            "export_no_website_csv": "data/no_website_leads.csv"
        }
        
        # Create data directory
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        
        with open(config_path, 'w') as f:
            json.dump(default_config, f, indent=2)
        
        print(f"Created default config at {config_path}")
        print("Edit this file to customize your settings.")
        return default_config
    
    with open(config_path, 'r') as f:
        return json.load(f)


def run_daily_scrape(config_path: str = "config/daily_config.json") -> None:
    """Run the daily scraping process"""
    config = load_config(config_path)
    
    # Handle both old single category and new multiple categories format
    categories = config.get('categories', [])
    if not categories and 'category' in config:
        categories = [config['category']]  # Backward compatibility
    
    # Create data directory
    db_dir = os.path.dirname(config['database_path'])
    os.makedirs(db_dir, exist_ok=True)
    
    # Initialize database
    create_database(config['database_path'])
    
    print(f"Starting daily scrape at {datetime.now()}")
    print(f"Categories: {', '.join(categories)}")
    print(f"Cities: {', '.join(config['cities'])}")
    print(f"Target: {config['max_no_website']} businesses with no website per category per city")
    print("-" * 60)
    
    total_new_leads = 0
    total_combinations = len(categories) * len(config['cities'])
    current_combination = 0
    
    for category in categories:
        for city in config['cities']:
            current_combination += 1
            print(f"\n[{current_combination}/{total_combinations}] Scraping {category} in {city}...")
            
            try:
                rows = scrape_rows(
                    category=category,
                    city=city,
                    max_no_website=config['max_no_website'],
                    headful=not config['headless'],
                    scroll_steps=config['scroll_steps']
                )
                
                if rows:
                    new_count = insert_new_leads(config['database_path'], rows, category, city)
                    total_new_leads += new_count
                    print(f"  Collected {len(rows)} total leads for {category} in {city}")
                else:
                    print(f"  No leads found for {category} in {city}")
                    
            except Exception as e:
                print(f"  Error scraping {category} in {city}: {e}")
                continue
    
    print(f"\n" + "=" * 60)
    print(f"Daily scrape completed!")
    print(f"Total new leads added: {total_new_leads}")
    print(f"Processed {len(categories)} categories across {len(config['cities'])} cities")
    
    # Export to CSV files
    print("\nExporting data...")
    export_to_csv(config['database_path'], config['export_csv'])
    export_to_csv(config['database_path'], config['export_no_website_csv'], 'no_website')
    
    print(f"Finished at {datetime.now()}")


def main():
    parser = argparse.ArgumentParser(description="Daily lead scraper for multiple cities")
    parser.add_argument("--config", default="config/daily_config.json", help="Path to configuration file")
    parser.add_argument("--export-only", action="store_true", help="Only export existing data to CSV")
    
    args = parser.parse_args()
    
    if args.export_only:
        config = load_config(args.config)
        print("Exporting existing data...")
        export_to_csv(config['database_path'], config['export_csv'])
        export_to_csv(config['database_path'], config['export_no_website_csv'], 'no_website')
    else:
        run_daily_scrape(args.config)


if __name__ == "__main__":
    main()
