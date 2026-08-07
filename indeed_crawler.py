#!/usr/bin/env python3
"""
Indeed Indonesia Job Crawler Script (Playwright)
-----------------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Indeed Indonesia.
Menggunakan Playwright dengan proteksi anti-bot stealth.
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


class IndeedJobCrawler:
    """Crawler class berbasis Playwright untuk lowongan pekerjaan di Indeed Indonesia."""

    BASE_URL = "https://id.indeed.com/jobs"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Jakarta", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk scraping Indeed."""
        encoded_kw = quote(self.keywords)
        encoded_loc = quote(self.location)
        logger.info(f"Starting Indeed crawler for '{self.keywords}' in '{self.location}' (Headless: {self.headless})...")

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=self.headless,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-blink-features=AutomationControlled"
                ]
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
            page = context.new_page()
            page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

            seen_job_ids = set()

            for page_num in range(max_pages):
                start = page_num * 10
                url = f"{self.BASE_URL}?q={encoded_kw}&l={encoded_loc}&start={start}"
                logger.info(f"Fetching Indeed page {page_num + 1}: {url}")

                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(3500)

                    card_elements = page.query_selector_all(
                        "div.job_seen_beacon, td.resultContent, div.cardOutline"
                    )

                    if not card_elements:
                        logger.info(f"No job cards found on Indeed page {page_num + 1}. Ending crawl.")
                        break

                    logger.info(f"Page {page_num + 1}: Found {len(card_elements)} job cards.")

                    for card in card_elements:
                        try:
                            title_elem = card.query_selector("h2.jobTitle, a[data-jk], h2")
                            title = title_elem.inner_text().strip() if title_elem else "N/A"

                            if title == "N/A" or not title:
                                continue

                            company_elem = card.query_selector("span[data-testid='company-name'], span.companyName")
                            company = company_elem.inner_text().strip() if company_elem else "N/A"

                            location_elem = card.query_selector("div[data-testid='text-location'], div.companyLocation")
                            location = location_elem.inner_text().strip() if location_elem else self.location

                            link_elem = card.query_selector("a[data-jk]") or title_elem
                            jk_val = link_elem.get_attribute("data-jk") if link_elem else None
                            
                            if jk_val:
                                job_id = jk_val
                                job_url = f"https://id.indeed.com/viewjob?jk={jk_val}"
                            else:
                                href = link_elem.get_attribute("href") if link_elem else ""
                                job_url = f"https://id.indeed.com{href}" if href.startswith("/") else href
                                job_id = f"indeed_{len(seen_job_ids)+1}"

                            if job_id in seen_job_ids:
                                continue
                            seen_job_ids.add(job_id)

                            salary_elem = card.query_selector("div.metadata.salary-snippet-container, div[data-testid='attribute_snippet']")
                            salary = salary_elem.inner_text().strip() if salary_elem else "N/A"

                            snippet_elem = card.query_selector("div.job-snippet, td.snippetContainer")
                            snippet_text = snippet_elem.inner_text().strip() if snippet_elem else "N/A"

                            description = snippet_text
                            if fetch_details and job_url.startswith("http"):
                                try:
                                    logger.info(f"Fetching detail for Indeed job ID: {job_id}...")
                                    detail_page = context.new_page()
                                    detail_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
                                    detail_page.wait_for_timeout(2000)
                                    desc_elem = detail_page.query_selector("div#jobDescriptionText, div.jobsearch-JobComponent-description")
                                    description = desc_elem.inner_text().strip() if desc_elem else snippet_text
                                    detail_page.close()
                                except Exception as d_err:
                                    logger.debug(f"Error fetching Indeed detail: {d_err}")

                            self.jobs_data.append({
                                "platform": "Indeed",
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
                            logger.debug(f"Error parsing Indeed card: {parse_err}")
                            continue

                    time.sleep(random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC))

                except Exception as page_err:
                    logger.error(f"Error crawling Indeed page {page_num + 1}: {page_err}")
                    break

            browser.close()

        logger.info(f"Finished Indeed crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.INDEED_OUTPUT_DIR):
        """Menyimpan data ke JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Indeed data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "indeed_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Indeed JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Indeed CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Indeed Indonesia Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Jakarta", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman yang akan dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.INDEED_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = IndeedJobCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
