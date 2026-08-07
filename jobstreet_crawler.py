#!/usr/bin/env python3
"""
Jobstreet Indonesia Job Crawler Script
--------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform Jobstreet ID (SEEK).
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


class JobstreetCrawler:
    """Crawler class berbasis HTTP request untuk Jobstreet Indonesia."""

    BASE_URL = "https://id.jobstreet.com/{kw_slug}-jobs/in-{loc_slug}"
    JOB_DETAIL_BASE = "https://id.jobstreet.com/job/{job_id}"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Jakarta"):
        self.keywords = keywords
        self.location = location
        self.session = requests.Session()
        self.session.headers.update(config.DEFAULT_HEADERS)
        self.jobs_data = []

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan crawling lowongan Jobstreet."""
        kw_slug = quote(self.keywords.replace(" ", "-").lower())
        loc_slug = quote(self.location.replace(" ", "-").lower())
        logger.info(f"Starting Jobstreet crawler for '{self.keywords}' in '{self.location}'...")

        seen_job_ids = set()

        for page in range(1, max_pages + 1):
            url = f"https://id.jobstreet.com/{kw_slug}-jobs/in-{loc_slug}?page={page}"
            logger.info(f"Fetching Jobstreet page {page}: {url}")

            try:
                res = self.session.get(url, timeout=config.DEFAULT_TIMEOUT_SEC)
                if res.status_code != 200:
                    logger.warning(f"Failed to fetch Jobstreet page {page} (Status: {res.status_code})")
                    break

                soup = BeautifulSoup(res.text, "html.parser")
                cards = soup.find_all("article") or soup.find_all("div", attrs={"data-card-type": True})

                if not cards:
                    logger.info(f"No job cards found on page {page}. Ending crawl.")
                    break

                logger.info(f"Page {page}: Found {len(cards)} job cards.")

                playwright_obj = None
                browser_obj = None
                detail_context = None

                if fetch_details:
                    from playwright.sync_api import sync_playwright
                    playwright_obj = sync_playwright().start()
                    browser_obj = playwright_obj.chromium.launch(
                        headless=True,
                        args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-blink-features=AutomationControlled"]
                    )
                    detail_context = browser_obj.new_context(
                        viewport={"width": 1280, "height": 800},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
                    )

                for card in cards:
                    try:
                        title_elem = card.find("a", attrs={"data-automation": "jobTitle"}) or card.find("a", attrs={"data-title": True}) or card.find("h1") or card.find("a")
                        title = title_elem.get_text(strip=True) if title_elem else "N/A"

                        if title == "N/A" or not title:
                            continue

                        company_elem = card.find("a", attrs={"data-automation": "jobCompany"}) or card.find("span", attrs={"data-automation": "jobCompany"})
                        company = company_elem.get_text(strip=True) if company_elem else "N/A"

                        location_elem = card.find("a", attrs={"data-automation": "jobLocation"}) or card.find("span", attrs={"data-automation": "jobLocation"})
                        location = location_elem.get_text(strip=True) if location_elem else self.location

                        href = title_elem.get("href", "") if title_elem else ""
                        job_url = f"https://id.jobstreet.com{href}" if href.startswith("/") else href

                        job_id = "N/A"
                        if "/job/" in href:
                            job_id = href.split("/job/")[-1].split("?")[0]
                        else:
                            card_id = card.get("data-job-id") or card.get("id")
                            if card_id:
                                job_id = str(card_id).replace("job-", "")

                        if job_id in seen_job_ids:
                            continue
                        seen_job_ids.add(job_id)

                        salary_elem = card.find("span", attrs={"data-automation": "jobSalary"})
                        salary = salary_elem.get_text(strip=True) if salary_elem else "N/A"

                        time_elem = card.find("span", attrs={"data-automation": "jobListingDate"})
                        posted_text = time_elem.get_text(strip=True) if time_elem else "N/A"

                        description = "N/A"
                        if fetch_details and job_id != "N/A":
                            description = self._fetch_detail_with_context(job_id, detail_context)

                        self.jobs_data.append({
                            "platform": "Jobstreet",
                            "job_id": job_id,
                            "title": title,
                            "company": company,
                            "location": location,
                            "salary": salary,
                            "posted_date": datetime.now().strftime("%Y-%m-%d"),
                            "posted_text": posted_text,
                            "job_url": job_url,
                            "description": description
                        })
                    except Exception as parse_err:
                        logger.debug(f"Error parsing Jobstreet card: {parse_err}")
                        continue

                if browser_obj:
                    browser_obj.close()
                if playwright_obj:
                    playwright_obj.stop()

                time.sleep(random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC))

            except Exception as e:
                logger.error(f"Error crawling Jobstreet page {page}: {e}")
                break

        logger.info(f"Finished Jobstreet crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def _fetch_detail_with_context(self, job_id, context):
        """Helper untuk mengambil detail lowongan Jobstreet menggunakan Playwright context."""
        url = self.JOB_DETAIL_BASE.format(job_id=job_id)
        try:
            logger.info(f"Fetching detail ({len(self.jobs_data)+1}) for Jobstreet job ID: {job_id}...")
            detail_page = context.new_page()
            detail_page.goto(url, wait_until="domcontentloaded", timeout=20000)
            detail_page.wait_for_timeout(2500)
            full_body = detail_page.inner_text("body").strip()
            detail_page.close()

            body = full_body

            # Strip top navigation header
            for kw in ["Quick apply\nSave", "Save\n\n", "Save\n", "Quick apply"]:
                if kw in body:
                    parts = body.split(kw, 1)
                    if len(parts) > 1 and len(parts[1].strip()) > 50:
                        body = parts[1].strip()
                        break

            # Strip bottom footer & recommendations
            for kw in ["Unlock job insights", "Employer questions", "Report this job", "Be the first to apply", "Sign In\nRegister"]:
                if kw in body:
                    body = body.split(kw)[0].strip()

            return body if len(body) > 20 else full_body[:1500]
        except Exception as e:
            logger.debug(f"Error fetching Jobstreet detail for ID {job_id}: {e}")
        return "N/A"




    def save_data(self, output_dir=config.JOBSTREET_OUTPUT_DIR):
        """Menyimpan data ke format JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Jobstreet data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "jobstreet_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Jobstreet JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Jobstreet CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Jobstreet Indonesia Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Jakarta", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman yang akan dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("-o", "--output-dir", type=str, default=config.JOBSTREET_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = JobstreetCrawler(keywords=args.keywords, location=args.location)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
