import argparse
import csv
import time
from typing import List, Dict, Optional

from urllib.parse import quote_plus

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager


def is_weak_website(url: Optional[str]) -> bool:
	if not url:
		return False
	url_l = url.lower()
	weak_domains = [
		"facebook.com",
		"m.facebook.com",
		"instagram.com",
		"x.com",
		"twitter.com",
		"yelp.com",
		"tripadvisor.com",
		"google.com/maps",
	]
	return any(domain in url_l for domain in weak_domains)


def clean_website(raw_url: Optional[str]) -> str:
	if not raw_url:
		return ""
	url = (raw_url or "").strip()
	# Reject obvious non-business or redirector URLs
	lower = url.lower()
	blocked = [
		"google.com/maps",
		"goo.gl/maps",
		"maps.app.goo.gl",
		"g.page/",
		"facebook.com/l.php",
	]
	if any(b in lower for b in blocked):
		return ""
	# Strip tracking parameters
	try:
		from urllib.parse import urlparse, urlunparse, parse_qsl
		parts = urlparse(url)
		query_items = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm") and k.lower() not in ("gclid", "fbclid")]
		clean_query = "&".join([f"{k}={v}" for k, v in query_items]) if query_items else ""
		clean = urlunparse((parts.scheme or "https", parts.netloc, parts.path, parts.params, clean_query, ""))
		return clean.rstrip("/")
	except Exception:
		return url


def classify_presence(website: Optional[str]) -> str:
	if not website:
		return "no_website"
	if is_weak_website(website):
		return "weak_website"
	return "has_website"


def build_search_url(category: str, city: str) -> str:
	q = quote_plus(f"{category} in {city}")
	return f"https://www.google.com/maps/search/{q}"


def create_driver(headless: bool) -> webdriver.Chrome:
	options = Options()
	if headless:
		options.add_argument("--headless=new")
	options.add_argument("--no-sandbox")
	options.add_argument("--disable-dev-shm-usage")
	options.add_argument("--window-size=1280,1000")
	service = Service(ChromeDriverManager().install())
	driver = webdriver.Chrome(service=service, options=options)
	driver.set_page_load_timeout(60)
	return driver


def wait_for_results(driver: webdriver.Chrome) -> None:
	WebDriverWait(driver, 30).until(
		EC.presence_of_element_located((By.XPATH, "//div[contains(@aria-label,'Results for') or contains(@aria-label,'results for') or @role='feed']"))
	)


def get_result_cards(driver: webdriver.Chrome) -> List:
	# Results typically inside a feed/scrollable list
	return driver.find_elements(By.XPATH, "//a[contains(@href,'/place/') and @role='article'] | //div[@role='feed']//a[contains(@href,'/place/')]")


def scroll_results(driver: webdriver.Chrome, steps: int = 20, pause: float = 0.8) -> None:
	# Scroll the left results panel
	panel_candidates = driver.find_elements(By.XPATH, "//div[@role='feed' or @aria-label='Results for' or contains(@aria-label,'results for')]")
	panel = panel_candidates[0] if panel_candidates else None
	if not panel:
		return
	for _ in range(steps):
		driver.execute_script("arguments[0].scrollTop = arguments[0].scrollTop + arguments[0].offsetHeight;", panel)
		time.sleep(pause)


def safe_text(driver: webdriver.Chrome, xpath: str) -> str:
	elements = driver.find_elements(By.XPATH, xpath)
	if not elements:
		return ""
	try:
		return elements[0].text.strip()
	except Exception:
		return ""


def safe_attr(driver: webdriver.Chrome, xpath: str, attr: str) -> str:
	elements = driver.find_elements(By.XPATH, xpath)
	if not elements:
		return ""
	try:
		return elements[0].get_attribute(attr) or ""
	except Exception:
		return ""


def _parse_phone_candidates(text: str) -> str:
	if not text:
		return ""
	import re as _re
	patterns = [
		# +1 123-456-7890, +44 20 1234 5678, etc.
		r"\+?\d{1,3}[\s-]?\(?\d{2,4}\)?[\s-]?\d{3,4}[\s-]?\d{3,4}",
		# (123) 456-7890
		r"\(\d{3}\)\s*\d{3}-\d{4}",
		# 123-456-7890
		r"\d{3}-\d{3}-\d{4}",
	]
	for pat in patterns:
		m = _re.search(pat, text)
		if m:
			return m.group(0)
	return ""


def extract_phone(driver: webdriver.Chrome) -> str:
	# direct tel link
	link = safe_attr(driver, "//a[starts-with(@href,'tel:')][1]", "href")
	if link:
		return link.replace("tel:", "").strip()
	# aria label on phone button
	aria = safe_attr(driver, "//button[@data-item-id='phone:tel'][1]", "aria-label")
	phone = _parse_phone_candidates(aria)
	if phone:
		return phone
	# text inside phone button
	btn_text = safe_text(driver, "//button[@data-item-id='phone:tel'][1]//div[contains(@class,'fontBody')]")
	phone = _parse_phone_candidates(btn_text)
	if phone:
		return phone
	# any aria-label containing 'phone'
	aria_any = safe_attr(driver, "//*[contains(translate(@aria-label,'PHONE','phone'),'phone')][1]", "aria-label")
	phone = _parse_phone_candidates(aria_any)
	return phone


def click_reveal_phone(driver: webdriver.Chrome) -> None:
	buttons = driver.find_elements(By.XPATH, "//button[@data-item-id='phone:tel']")
	if not buttons:
		return
	btn = buttons[0]
	try:
		driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
		time.sleep(0.2)
		btn.click()
		time.sleep(0.8)
	except Exception:
		return


def parse_rating_from_aria(label: str) -> str:
	# e.g., "4.5 stars"
	if not label:
		return ""
	parts = label.split(" ")
	return parts[0] if parts else ""


def open_card_and_extract(driver: webdriver.Chrome, card_el) -> Dict:
	# Open in the same tab
	driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", card_el)
	time.sleep(0.2)
	card_el.click()
	
	# Wait for place details to load
	WebDriverWait(driver, 20).until(
		EC.presence_of_element_located((By.XPATH, "//div[@role='main' and @aria-label]//h1[last()]"))
	)
	
	# Extract based on your identified patterns
	name = safe_text(driver, "//div[@role='main' and @aria-label]//h1[last()]")
	
	# Website - look for data-tooltip="Open website"
	website = safe_attr(driver, "//a[@data-tooltip='Open website'][1]", "href")
	website = clean_website(website)
	
	# Phone - look for data-tooltip="Copy phone number"
	phone = safe_attr(driver, "//button[@data-tooltip='Copy phone number'][1]", "aria-label")
	if not phone:
		phone = safe_text(driver, "//button[@data-tooltip='Copy phone number'][1]")
	phone = _parse_phone_candidates(phone)
	
	# Rating - look for span with aria-label containing "star"
	rating_aria = safe_attr(driver, "//span[contains(@aria-label, 'star')][preceding-sibling::span[1]]", "aria-label")
	rating = parse_rating_from_aria(rating_aria)
	
	# Reviews - look for span containing "review" in aria-label starting with "("
	reviews_text = safe_text(driver, "//span[contains(@aria-label, 'review') and starts-with(text(), '(')]")
	
	# Address - usually in a button or div near other contact info
	address = safe_text(driver, "//button[@data-item-id='address']//div[contains(@class,'fontBody')] | //div[contains(@class,'Io6YTe') and @aria-label]")
	
	place_url = driver.current_url
	presence = classify_presence(website)
	
	return {
		"name": name,
		"address": address,
		"phone": phone,
		"website": website,
		"presence": presence,
		"google_maps_url": place_url,
		"rating": rating,
		"reviews_label": reviews_text,
	}


def export_csv(rows: List[Dict], output_path: str) -> None:
	fieldnames = [
		"name",
		"address",
		"phone",
		"website",
		"presence",
		"google_maps_url",
		"rating",
		"reviews_label",
	]
	with open(output_path, "w", newline="", encoding="utf-8") as f:
		writer = csv.DictWriter(f, fieldnames=fieldnames)
		writer.writeheader()
		for row in rows:
			writer.writerow(row)


def run(category: str, city: str, output: str, max_results: int, headful: bool, scroll_steps: int) -> None:
	url = build_search_url(category, city)
	print(f"Opening: {url}")
	driver = create_driver(headless=not headful)
	try:
		driver.get(url)
		wait_for_results(driver)
		rows: List[Dict] = []
		scrolled = 0
		while len(rows) < max_results and scrolled <= scroll_steps:
			cards = get_result_cards(driver)
			if not cards:
				break
			for card in cards:
				if len(rows) >= max_results:
					break
				try:
					data = open_card_and_extract(driver, card)
					if data.get("name"):
						print(f"[{len(rows)+1}] {data['name']} - {data['presence']}")
						rows.append(data)
					# back to results
					webdriver.ActionChains(driver).key_down("\ue012").key_up("\ue012").perform()  # ESC
					time.sleep(0.2)
				except Exception:
					# ignore individual failures, continue
					pass
			scroll_results(driver, steps=3, pause=0.6)
			scrolled += 3
		export_csv(rows, output)
		print(f"Saved {len(rows)} rows to {output}")
	finally:
		driver.quit()


def scrape_rows(category: str, city: str, max_no_website: int = 20, headful: bool = False, scroll_steps: int = 30) -> List[Dict]:
	url = build_search_url(category, city)
	driver = create_driver(headless=not headful)
	try:
		driver.get(url)
		wait_for_results(driver)
		rows: List[Dict] = []
		no_website_count = 0
		scrolled = 0
		processed_cards = set()  # Track processed cards to avoid duplicates
		
		while no_website_count < max_no_website and scrolled <= scroll_steps:
			cards = get_result_cards(driver)
			if not cards:
				break
				
			new_cards_found = False
			for card in cards:
				# Skip if we've already processed this card
				card_href = card.get_attribute("href") or ""
				if card_href in processed_cards:
					continue
				processed_cards.add(card_href)
				new_cards_found = True
				
				try:
					data = open_card_and_extract(driver, card)
					if data.get("name"):
						rows.append(data)
						# Count businesses with no website
						if data.get("presence") == "no_website":
							no_website_count += 1
							print(f"Found {no_website_count}/{max_no_website} no-website businesses: {data['name']}")
						else:
							print(f"Collected: {data['name']} - {data['presence']}")
						
						# Stop if we've found enough no-website businesses
						if no_website_count >= max_no_website:
							break
					
					webdriver.ActionChains(driver).key_down("\ue012").key_up("\ue012").perform()
					time.sleep(0.2)
				except Exception:
					pass
			
			# Only scroll if we found new cards, otherwise we might be at the end
			if new_cards_found and no_website_count < max_no_website:
				scroll_results(driver, steps=3, pause=0.6)
				scrolled += 3
			else:
				break
				
		print(f"Scraping completed. Found {no_website_count} businesses with no website out of {len(rows)} total businesses.")
		return rows
	finally:
		driver.quit()


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Scrape Google Maps results without API (Selenium)")
	parser.add_argument("--category", required=True, help="Business category, e.g., 'plumber'")
	parser.add_argument("--city", required=True, help="City/Area, e.g., 'Austin, TX'")
	parser.add_argument("--output", default="leads_scraped.csv", help="Output CSV path")
	parser.add_argument("--max-no-website", type=int, default=20, help="Stop after finding this many businesses with no website")
	parser.add_argument("--headful", action="store_true", help="Show browser window (default headless)")
	parser.add_argument("--scroll-steps", type=int, default=30, help="How many scroll batches to attempt")
	return parser.parse_args()


def main() -> None:
	args = parse_args()
	run(
		category=args.category,
		city=args.city,
		output=args.output,
		max_results=args.max_no_website,
		headful=args.headful,
		scroll_steps=args.scroll_steps,
	)


if __name__ == "__main__":
	main()


