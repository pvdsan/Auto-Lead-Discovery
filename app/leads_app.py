import io
import csv
from typing import List, Dict

import streamlit as st

# Ensure project root is on sys.path so we can import scripts.maps_scrape
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
	sys.path.insert(0, str(PROJECT_ROOT))

from scripts.maps_scrape import scrape_rows


def normalize_business_name(name: str) -> str:
	"""Normalize business name for deduplication"""
	if not name:
		return ""
	# Convert to lowercase and remove common suffixes/variations
	normalized = name.lower().strip()
	# Remove common business suffixes
	suffixes = [" llc", " inc", " corp", " corporation", " ltd", " limited", 
	           " company", " co", " &amp;", " and", " - ", " –", " —"]
	for suffix in suffixes:
		if normalized.endswith(suffix):
			normalized = normalized[:-len(suffix)].strip()
	# Remove extra whitespace and punctuation
	import re
	normalized = re.sub(r'[^\w\s]', '', normalized)
	normalized = re.sub(r'\s+', ' ', normalized).strip()
	return normalized


def extract_domain(website: str) -> str:
	"""Extract domain from website URL"""
	if not website:
		return ""
	try:
		from urllib.parse import urlparse
		parsed = urlparse(website if website.startswith('http') else f"https://{website}")
		domain = parsed.netloc.lower()
		# Remove www prefix
		if domain.startswith('www.'):
			domain = domain[4:]
		return domain
	except Exception:
		return website.lower().split('?')[0].rstrip('/')


def dedupe_rows(rows: List[Dict]) -> List[Dict]:
	seen_keys = set()
	deduped: List[Dict] = []
	for r in rows:
		# Use domain + normalized name for deduplication
		domain = extract_domain(r.get("website") or "")
		name = normalize_business_name(r.get("name") or "")
		
		# Create key: if we have a website, use domain+name; otherwise use name+phone
		if domain:
			key = f"domain:{domain}|name:{name}"
		else:
			phone = (r.get("phone") or "").strip()
			key = f"name:{name}|phone:{phone}" if name and phone else f"name:{name}"
		
		if key and key not in seen_keys:
			seen_keys.add(key)
			deduped.append(r)
	return deduped


def main() -> None:
	st.set_page_config(page_title="Lead Extractor", layout="wide")
	st.title("Google Maps Lead Extractor (No API)")
	with st.sidebar:
		category = st.text_input("Category", value="plumber")
		city = st.text_input("City", value="Austin, TX")
		max_no_website = st.number_input("Target: businesses with no website", min_value=1, max_value=100, value=20, step=5)
		headful = st.checkbox("Show browser (headful)", value=False)
		start = st.button("Run Scrape")

	if start:
		with st.status("Scraping Google Maps...", expanded=True):
			try:
				rows: List[Dict] = scrape_rows(category=category, city=city, max_no_website=int(max_no_website), headful=headful)
				d_rows = dedupe_rows(rows)
				st.write(f"Collected {len(rows)} leads; {len(d_rows)} after dedupe.")
			except Exception as e:
				st.error(f"Scrape failed: {e}")
				return

		if rows:
			st.subheader("Preview")
			st.dataframe(d_rows, use_container_width=True)
			buf = io.StringIO()
			writer = csv.DictWriter(buf, fieldnames=list(d_rows[0].keys()))
			writer.writeheader()
			for r in d_rows:
				writer.writerow(r)
			st.download_button(
				"Download CSV",
				buf.getvalue().encode("utf-8"),
				"leads_scraped.csv",
				"text/csv",
			)
		else:
			st.info("No results found.")


if __name__ == "__main__":
	main()


