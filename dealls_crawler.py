#!/usr/bin/env python3
"""
Dealls Job Crawler Script (Playwright)
-------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Dealls (dealls.com).
Menggunakan Playwright dengan parameter pencarian resmi `?searchJob=...`.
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

import pandas as pd
from playwright.sync_api import sync_playwright

import config

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


class DeallsJobCrawler:
    """Crawler class berbasis Playwright untuk lowongan pekerjaan di Dealls."""

    BASE_URL = "https://dealls.com/"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk scraping Dealls."""
        encoded_kw = quote(self.keywords.strip())
        target_url = f"{self.BASE_URL}?searchJob={encoded_kw}" if self.keywords.strip() else self.BASE_URL

        logger.info(f"Starting Dealls crawler for '{self.keywords}' on {target_url} (Headless: {self.headless})...")

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=self.headless,
                args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-blink-features=AutomationControlled"]
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
            page = context.new_page()
            page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

            try:
                logger.info(f"Navigating to {target_url}...")
                page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4500)

                # Scroll to load dynamic items
                scroll_count = min(max_pages * 4, 12)
                for _ in range(scroll_count):
                    page.evaluate("window.scrollBy(0, 800)")
                    time.sleep(1.2)

                body_text = page.inner_text("body")
                lines = [l.strip() for l in body_text.splitlines() if l.strip()]

                seen_titles = set()
                i = 0
                while i < len(lines) - 4:
                    line = lines[i]

                    # Check if line + 2 contains work type (Penuh waktu, Kontrak, Magang)
                    if i + 2 < len(lines) and any(wt in lines[i+2] for wt in ["Penuh waktu", "Kontrak", "Magang", "Paruh waktu"]):
                        title = line
                        company = lines[i+1] if i+1 < len(lines) else "N/A"
                        work_type = lines[i+2]
                        location = lines[i+3] if i+3 < len(lines) else self.location
                        exp = lines[i+4] if i+4 < len(lines) else "N/A"
                        salary = lines[i+5] if i+5 < len(lines) and ("Rp" in lines[i+5] or "Negotiable" in lines[i+5]) else "N/A"

                        unique_key = f"{title}_{company}"
                        if unique_key in seen_titles:
                            i += 1
                            continue
                        seen_titles.add(unique_key)

                        job_id = f"dealls_{len(self.jobs_data)+1}"
                        job_url = target_url

                        description = f"Job Title: {title}\nCompany: {company}\nWork Type: {work_type}\nLocation: {location}\nExperience: {exp}\nSalary: {salary}"

                        self.jobs_data.append({
                            "platform": "Dealls",
                            "job_id": job_id,
                            "title": title,
                            "company": company,
                            "location": location,
                            "salary": salary,
                            "posted_date": datetime.now().strftime("%Y-%m-%d"),
                            "job_url": job_url,
                            "description": description
                        })
                        i += 5
                    else:
                        i += 1

            except Exception as e:
                logger.error(f"Error during Dealls Playwright execution: {e}")
            finally:
                browser.close()

        logger.info(f"Finished Dealls crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.DEALLS_OUTPUT_DIR):
        """Menyimpan data ke JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Dealls data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "dealls_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Dealls JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Dealls CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Dealls Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Indonesia", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman/batch yang dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.DEALLS_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = DeallsJobCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
