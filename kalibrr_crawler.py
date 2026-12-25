#!/usr/bin/env python3
"""
Kalibrr Job Crawler Script
--------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Kalibrr.
Menggunakan HTTP requests & BeautifulSoup.
"""

import os
import sys
import time
import json
import random
import logging
import argparse
from datetime import datetime
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
import pandas as pd

import config

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


class KalibrrCrawler:
    """Crawler class untuk lowongan pekerjaan di Kalibrr."""

    API_URL = "https://www.kalibrr.com/kjs/job_board/search"
    PAGE_URL = "https://www.kalibrr.com/job-board/te/{kw_slug}/co/{loc_slug}/{page}"
    KNOWN_COUNTRIES = ["indonesia", "philippines", "vietnam", "singapore", "malaysia", "thailand"]

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia"):
        self.keywords = keywords
        self.location = location
        self.session = requests.Session()
        self.session.headers.update(config.DEFAULT_HEADERS)
        self.jobs_data = []
        self.error = None

    def _clean_html(self, html_content):
        """Membersihkan tag HTML menjadi plain text."""
        if not html_content:
            return ""
        soup = BeautifulSoup(html_content, "html.parser")
        lines = [line.strip() for line in soup.get_text(separator="\n").splitlines() if line.strip()]
        return "\n".join(lines)

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan crawling lowongan Kalibrr."""
        logger.info(f"Starting Kalibrr crawler for '{self.keywords}' in '{self.location}'...")

        seen_urls = set()
        limit = 15
        loc_lower = self.location.strip().lower() if self.location else ""
        is_city_search = loc_lower and loc_lower not in self.KNOWN_COUNTRIES and loc_lower not in ["all", "any"]

        page = 1
        collected_pages = 0

        while collected_pages < max_pages:
            offset = (page - 1) * limit
            logger.info(f"Fetching Kalibrr page {page} (offset: {offset})...")

            params = {
                "limit": limit,
                "offset": offset,
                "text": self.keywords
            }
            
            # Kalibrr API 'country' parameter only accepts valid country names.
            # Passing a city name like 'Jakarta' breaks search keyword filtering.
            if loc_lower in self.KNOWN_COUNTRIES:
                params["country"] = self.location.capitalize()
            elif is_city_search:
                params["country"] = "Indonesia"

            page_jobs = []

            # 1. Coba via Direct API Endpoint
            try:
                res = self.session.get(self.API_URL, params=params, timeout=config.DEFAULT_TIMEOUT_SEC)
                if res.status_code == 200:
                    api_data = res.json()
                    page_jobs = api_data.get("jobs", [])
                    self.error = None
                else:
                    self.error = f"HTTP {res.status_code}"
            except Exception as err:
                self.error = str(err)
                logger.warning(f"API fetch failed: {err}")

            # 2. Fallback via __NEXT_DATA__ jika API tidak merespons
            if not page_jobs:
                try:
                    kw_slug = quote(self.keywords.replace(" ", "-"))
                    loc_slug = quote(self.location.replace(" ", "-"))
                    url = self.PAGE_URL.format(kw_slug=kw_slug, loc_slug=loc_slug, page=page)
                    res = self.session.get(url, timeout=config.DEFAULT_TIMEOUT_SEC)
                    if res.status_code == 200:
                        soup = BeautifulSoup(res.text, "html.parser")
                        script = soup.find("script", id="__NEXT_DATA__")
                        if script and script.string:
                            next_data = json.loads(script.string)
                            page_jobs = next_data.get("props", {}).get("pageProps", {}).get("jobs", [])
                except Exception as err:
                    logger.debug(f"HTML fallback failed: {err}")

            if not page_jobs:
                logger.info(f"No job results found on page {page}. Ending crawl.")
                break

            logger.info(f"Page {page}: Retrieved {len(page_jobs)} raw jobs from Kalibrr.")

            added_in_this_page = 0
            for job in page_jobs:
                try:
                    job_id = str(job.get("id", ""))
                    title = job.get("name") or job.get("title", "N/A")

                    company_info = job.get("company") or job.get("company_info") or job.get("companyInfo") or {}
                    company = company_info.get("name") or job.get("company_name") or job.get("companyName") or "N/A"

                    c_code = company_info.get("code")
                    slug = job.get("slug")
                    if c_code and job_id and slug:
                        job_url = f"https://www.kalibrr.com/c/{c_code}/jobs/{job_id}/{slug}"
                    elif job_id:
                        job_url = f"https://www.kalibrr.com/job/{job_id}"
                    else:
                        job_url = "N/A"

                    if job_url in seen_urls:
                        continue

                    # Extract location
                    google_loc = job.get("google_location") or job.get("googleLocation") or {}
                    addr = google_loc.get("address_components") or google_loc.get("addressComponents") or {}
                    city = addr.get("city")
                    country = addr.get("country")
                    region = addr.get("region")

                    if city and country:
                        loc_str = f"{city}, {country}"
                    elif region and country:
                        loc_str = f"{region}, {country}"
                    elif country:
                        loc_str = country
                    else:
                        loc_str = self.location

                    # If user searched for a specific city (e.g. Jakarta), post-filter by location
                    if is_city_search:
                        full_loc_check = f"{loc_str} {city or ''} {region or ''}".lower()
                        if loc_lower not in full_loc_check:
                            continue

                    seen_urls.add(job_url)

                    # Extract post date
                    raw_date = job.get("activation_date") or job.get("activationDate") or job.get("created_at") or job.get("createdAt")
                    if raw_date:
                        posted_date = raw_date.split("T")[0]
                    else:
                        posted_date = datetime.now().strftime("%Y-%m-%d")

                    # Extract description
                    raw_desc = self._clean_html(job.get("description"))
                    raw_qual = self._clean_html(job.get("qualifications"))
                    if raw_qual:
                        description = f"{raw_desc}\n\nQualifications:\n{raw_qual}".strip()
                    else:
                        description = raw_desc or "N/A"

                    if fetch_details and description == "N/A" and job_url.startswith("http"):
                        description = self.fetch_job_detail(job_url)
                        time.sleep(random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC))

                    self.jobs_data.append({
                        "platform": "Kalibrr",
                        "job_id": job_id or f"kalibrr_{len(seen_urls)}",
                        "title": title,
                        "company": company,
                        "location": loc_str,
                        "posted_date": posted_date,
                        "job_url": job_url,
                        "description": description
                    })
                    added_in_this_page += 1
                except Exception as parse_err:
                    logger.debug(f"Error processing job item: {parse_err}")
                    continue

            collected_pages += 1
            page += 1
            time.sleep(random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC))

        logger.info(f"Finished Kalibrr crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def fetch_job_detail(self, job_url):
        """Mengambil detail deskripsi pekerjaan Kalibrr."""
        try:
            res = self.session.get(job_url, timeout=config.DEFAULT_TIMEOUT_SEC)
            if res.status_code == 200:
                soup = BeautifulSoup(res.text, "html.parser")
                desc_elem = soup.find("div", attrs={"itemprop": "description"}) or soup.find("div", class_=lambda c: c and "description" in c)
                if desc_elem:
                    return self._clean_html(str(desc_elem))
        except Exception as e:
            logger.debug(f"Error fetching Kalibrr detail for {job_url}: {e}")
        return "N/A"

    def save_data(self, output_dir=config.KALIBRR_OUTPUT_DIR):
        """Menyimpan data ke format JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Kalibrr data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "kalibrr_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Kalibrr JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Kalibrr CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Kalibrr Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Indonesia", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman yang akan dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("-o", "--output-dir", type=str, default=config.KALIBRR_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = KalibrrCrawler(keywords=args.keywords, location=args.location)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()


