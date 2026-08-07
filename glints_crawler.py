#!/usr/bin/env python3
"""
Glints Job Crawler Script (Playwright)
---------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Glints Indonesia.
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


class GlintsJobCrawler:
    """Crawler class berbasis Playwright untuk lowongan pekerjaan di Glints."""

    BASE_URL = "https://glints.com/id/opportunities/jobs/explore"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk scraping lowongan Glints."""
        encoded_kw = self.keywords.replace(" ", "%20")
        target_url = f"{self.BASE_URL}?keyword={encoded_kw}"
        logger.info(f"Starting Glints crawler for '{self.keywords}' (Headless: {self.headless})...")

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

            try:
                logger.info(f"Navigating to {target_url}...")
                page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)

                # Scroll to load dynamic items
                for _ in range(3):
                    page.evaluate("window.scrollBy(0, 800)")
                    time.sleep(1.5)

                card_elements = page.query_selector_all("a[href*='/opportunities/jobs/']")
                logger.info(f"Found {len(card_elements)} job link elements on Glints.")

                seen_urls = set()
                for idx, card in enumerate(card_elements, 1):
                    try:
                        href = card.get_attribute("href") or ""
                        if not href or "/opportunities/jobs/" not in href:
                            continue

                        clean_href = href.split("?")[0]
                        job_url = f"https://glints.com{clean_href}" if clean_href.startswith("/") else clean_href

                        if job_url in seen_urls:
                            continue
                        seen_urls.add(job_url)

                        title = card.inner_text().strip().split("\n")[0]
                        if not title or len(title) < 2:
                            continue

                        job_id = clean_href.split("/")[-1]

                        # Parent container for company & location info
                        parent = card.evaluate_handle("node => node.closest('div[class*=\"JobCard\"]') || node.parentElement")
                        parent_elem = parent.as_element() if parent else card

                        company = "N/A"
                        location = self.location
                        salary = "N/A"

                        if parent_elem:
                            full_text = parent_elem.inner_text().strip()
                            lines = [l.strip() for l in full_text.splitlines() if l.strip()]

                            # Filter lines
                            for line in lines:
                                if title.lower() in line.lower() and len(line) < len(title) + 5:
                                    continue  # Skip title line

                                is_sal = any(curr in line for curr in ["Rp", "IDR", "$", "₫", "Gaji", "USD", "SGD"])
                                is_work = any(wt in line for wt in ["Penuh Waktu", "Kontrak", "Magang", "Paruh Waktu", "Kerja di lokasi", "Remote", "Hybrid"])

                                if is_sal:
                                    # Strip out duplicated title if present in salary string
                                    sal_clean = line
                                    if title.lower() in sal_clean.lower():
                                        sal_clean = sal_clean.lower().replace(title.lower(), "").strip()
                                        sal_clean = line[len(line) - len(sal_clean):].strip()
                                    salary = sal_clean if sal_clean else line
                                elif not is_work and company == "N/A" and len(line) > 1:
                                    company = line
                                elif not is_sal and not is_work and ("Jakarta" in line or "Jawa" in line or "Banten" in line or "Vietnam" in line or "Indonesia" in line or "," in line):
                                    location = line

                        description = "N/A"
                        if fetch_details and job_url.startswith("http"):
                            try:
                                logger.info(f"Fetching detail ({len(self.jobs_data)+1}) for Glints job ID: {job_id}...")
                                detail_page = context.new_page()
                                detail_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
                                detail_page.wait_for_timeout(2500)

                                # Extract Company from Detail Page if missing/unclean
                                comp_elem = detail_page.query_selector("a[href*='/companies/'], div[class*='Company'], h2[class*='Company']")
                                if comp_elem:
                                    comp_text = comp_elem.inner_text().strip()
                                    if comp_text and "Lowongan" not in comp_text:
                                        company = comp_text.split("\n")[-1]

                                # Extract Salary from Detail Page
                                sal_elem = detail_page.query_selector("div[class*='Salary'], span[class*='Salary']")
                                if sal_elem and sal_elem.inner_text().strip():
                                    salary = sal_elem.inner_text().strip()

                                # Extract Description from Detail Page
                                desc_elem = detail_page.query_selector("div[class*='OpportunityDetail'], div[class*='JobDescription'], div[class*='TabContent'], main section")
                                if desc_elem:
                                    description = desc_elem.inner_text().strip()

                                detail_page.close()
                            except Exception as d_err:
                                logger.debug(f"Error fetching detail for {job_url}: {d_err}")

                        self.jobs_data.append({
                            "platform": "Glints",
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
                        logger.debug(f"Error parsing Glints card #{idx}: {parse_err}")
                        continue



            except Exception as e:
                logger.error(f"Error during Glints Playwright execution: {e}")
            finally:
                browser.close()

        logger.info(f"Finished Glints crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.GLINTS_OUTPUT_DIR):
        """Menyimpan data ke JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Glints jobs data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "glints_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Glints JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Glints CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Glints Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Indonesia", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman/batch yang dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.GLINTS_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = GlintsJobCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
