#!/usr/bin/env python3
"""
Kupu Job Crawler Script (Playwright)
------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Kupu (kupu.id).
Menggunakan Playwright.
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


class KupuJobCrawler:
    """Crawler class berbasis Playwright untuk lowongan pekerjaan di Kupu."""

    BASE_URL = "https://www.kupu.id/"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk scraping Kupu."""
        encoded_kw = quote(self.keywords)
        target_url = f"{self.BASE_URL}?keyword={encoded_kw}"
        logger.info(f"Starting Kupu crawler for '{self.keywords}' (Headless: {self.headless})...")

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
                page.wait_for_timeout(4000)

                # Scroll to load dynamic items
                for _ in range(3):
                    page.evaluate("window.scrollBy(0, 800)")
                    time.sleep(1.5)

                card_elements = page.query_selector_all(
                    "div[class*='JobCard'], div[class*='job-item'], div[class*='card'], a[href*='/job/']"
                )

                if not card_elements:
                    card_elements = page.query_selector_all("a[href*='kupu.id']")

                logger.info(f"Found {len(card_elements)} job card elements on Kupu.")

                seen_urls = set()
                for idx, card in enumerate(card_elements[:max_pages * 10], 1):
                    try:
                        title_elem = card.query_selector("h3, h2, span[class*='title'], div[class*='title']")
                        title = title_elem.inner_text().strip() if title_elem else ""

                        if not title or len(title) < 3:
                            continue

                        company_elem = card.query_selector("div[class*='company'], span[class*='company'], p[class*='company']")
                        company = company_elem.inner_text().strip() if company_elem else "N/A"

                        location_elem = card.query_selector("div[class*='location'], span[class*='location']")
                        location = location_elem.inner_text().strip() if location_elem else self.location

                        link_elem = card if card.evaluate("node => node.tagName") == "A" else card.query_selector("a[href*='/job']")
                        href = link_elem.get_attribute("href") if link_elem else ""
                        job_url = f"https://www.kupu.id{href}" if href.startswith("/") else href

                        if not job_url or job_url in seen_urls:
                            continue
                        seen_urls.add(job_url)

                        job_id = job_url.split("/")[-1].split("?")[0] if job_url else f"kupu_{idx}"

                        salary_elem = card.query_selector("span[class*='salary'], div[class*='salary']")
                        salary = salary_elem.inner_text().strip() if salary_elem else "N/A"

                        description = "N/A"
                        if fetch_details and job_url.startswith("http"):
                            try:
                                logger.info(f"Fetching detail for Kupu job ID: {job_id}...")
                                detail_page = context.new_page()
                                detail_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
                                detail_page.wait_for_timeout(2000)
                                desc_elem = detail_page.query_selector("div[class*='description'], div[class*='detail']")
                                description = desc_elem.inner_text().strip() if desc_elem else "N/A"
                                detail_page.close()
                            except Exception as d_err:
                                logger.debug(f"Error fetching Kupu detail: {d_err}")

                        self.jobs_data.append({
                            "platform": "Kupu",
                            "job_id": job_id,
                            "title": title,
                            "company": company,
                            "location": location,
                            "salary": salary,
                            "posted_date": datetime.now().strftime("%Y-%m-%d"),
                            "job_url": job_url,
                            "description": description
                        })
                    except Exception as parse_err:
                        logger.debug(f"Error parsing Kupu card #{idx}: {parse_err}")
                        continue

            except Exception as e:
                logger.error(f"Error during Kupu Playwright execution: {e}")
            finally:
                browser.close()

        logger.info(f"Finished Kupu crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.KUPU_OUTPUT_DIR):
        """Menyimpan data ke JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Kupu data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "kupu_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Kupu JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Kupu CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Kupu Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Indonesia", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman/batch yang dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.KUPU_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = KupuJobCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
