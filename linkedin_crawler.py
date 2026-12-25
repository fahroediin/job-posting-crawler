#!/usr/bin/env python3
"""
LinkedIn Public Job Crawler Script
-----------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan publik di LinkedIn.
Menggunakan HTTP requests & BeautifulSoup dengan fitur delay acak dan proteksi User-Agent.
"""

import os
import sys
import time
import json
import random
import logging
import argparse
from urllib.parse import quote
from datetime import datetime

import requests
from bs4 import BeautifulSoup
import pandas as pd

try:
    # pyrefly: ignore [missing-import]
    from fake_useragent import UserAgent
    ua_generator = UserAgent()
except Exception:
    ua_generator = None

import config

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class LinkedInJobCrawler:
    """Crawler class untuk mengambil lowongan kerja publik LinkedIn."""

    BASE_SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    JOB_DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location=config.DEFAULT_LOCATION, time_filter=None, target_date=None):
        self.keywords = keywords
        self.location = location
        self.time_filter = time_filter
        self.target_date = target_date  # Format YYYY-MM-DD
        self.session = requests.Session()
        self.jobs_data = []
        self.error = None

    def _get_random_headers(self):
        """Menghasilkan header HTTP dengan User-Agent acak."""
        headers = config.DEFAULT_HEADERS.copy()
        if ua_generator:
            try:
                headers["User-Agent"] = ua_generator.random
            except Exception:
                pass
        return headers

    def _random_delay(self):
        """Menambahkan jeda acak untuk mensimulasikan lalu lintas manusia."""
        delay = random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC)
        logger.debug(f"Waiting for {delay:.2f} seconds...")
        time.sleep(delay)

    def fetch_job_list(self, start=0, retries=2):
        """Mengambil halaman berisi daftar job posting."""
        params = {
            "keywords": self.keywords,
            "location": self.location,
            "start": start
        }
        
        # Apply time posted filter if specified (e.g. 24h, 1w, 1m)
        if self.time_filter:
            tpr_val = config.TIME_POSTED_MAP.get(self.time_filter.lower(), self.time_filter)
            params["f_TPR"] = tpr_val

        headers = self._get_random_headers()
        
        for attempt in range(1, retries + 1):
            try:
                logger.info(f"Fetching job listings (Attempt {attempt}): keywords='{self.keywords}', location='{self.location}', start={start}, filter='{self.time_filter or 'All'}'")
                response = self.session.get(self.BASE_SEARCH_URL, params=params, headers=headers, timeout=config.DEFAULT_TIMEOUT_SEC)
                
                if response.status_code == 429:
                    self.error = "HTTP 429, dibatasi LinkedIn"
                    logger.warning("HTTP 429 Too Many Requests detected. Pausing for 15 seconds...")
                    time.sleep(15)
                    continue
                
                if response.status_code != 200:
                    self.error = f"HTTP {response.status_code}"
                    logger.error(f"Failed to fetch job list. Status code: {response.status_code}")
                    return []

                self.error = None
                return self._parse_job_cards(response.text)
            except requests.RequestException as e:
                self.error = str(e)
                logger.warning(f"Attempt {attempt} failed: {e}")
                if attempt < retries:
                    time.sleep(3)
                else:
                    logger.error(f"All retries failed for start={start}.")
                    return []

    def _parse_job_cards(self, html_content):
        """Memproses HTML elemen kartu pekerjaan."""
        soup = BeautifulSoup(html_content, "html.parser")
        job_cards = soup.find_all("li")
        parsed_jobs = []

        for card in job_cards:
            try:
                # Job Title & URL
                title_elem = card.find("h3", class_=lambda c: c and "job-search-card__title" in c) or card.find("h3")
                link_elem = card.find("a", class_=lambda c: c and "base-card__full-link" in c) or card.find("a")
                
                title = title_elem.get_text(strip=True) if title_elem else "N/A"
                job_url = link_elem["href"].split("?")[0] if link_elem and "href" in link_elem.attrs else "N/A"

                # Extract Job ID from URL or URN
                job_id = "N/A"
                entity_urn = card.find("div", attrs={"data-entity-urn": True})
                if entity_urn:
                    urn_val = entity_urn.get("data-entity-urn", "")
                    if ":" in urn_val:
                        job_id = urn_val.split(":")[-1]
                elif job_url != "N/A" and "-" in job_url:
                    parts = job_url.split("-")
                    if parts[-1].isdigit():
                        job_id = parts[-1]

                # Company Name
                company_elem = card.find("h4", class_=lambda c: c and "job-search-card__company-name" in c) or card.find("h4")
                company = company_elem.get_text(strip=True) if company_elem else "N/A"

                # Location
                location_elem = card.find("span", class_=lambda c: c and "job-search-card__location" in c)
                location = location_elem.get_text(strip=True) if location_elem else "N/A"

                # Posted Time
                time_elem = card.find("time")
                posted_date = time_elem.get("datetime", "N/A") if time_elem else "N/A"
                posted_text = time_elem.get_text(strip=True) if time_elem else "N/A"

                if title != "N/A":
                    parsed_jobs.append({
                        "platform": "LinkedIn",
                        "job_id": job_id,
                        "title": title,
                        "company": company,
                        "location": location,
                        "posted_date": posted_date,
                        "posted_text": posted_text,
                        "job_url": job_url,
                        "description": "N/A"
                    })
            except Exception as e:
                logger.debug(f"Error parsing individual job card: {e}")
                continue

        return parsed_jobs

    def fetch_job_detail(self, job_id):
        """Mengambil deskripsi detail pekerjaan berdasarkan ID pekerjaan."""
        if not job_id or job_id == "N/A":
            return "N/A"

        url = self.JOB_DETAIL_URL.format(job_id=job_id)
        headers = self._get_random_headers()

        try:
            response = self.session.get(url, headers=headers, timeout=config.DEFAULT_TIMEOUT_SEC)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "html.parser")
                desc_elem = soup.find("div", class_=lambda c: c and "show-more-less-html__markup" in c) or soup.find("section")
                return desc_elem.get_text(separator="\n", strip=True) if desc_elem else "N/A"
        except Exception as e:
            logger.debug(f"Error fetching job detail for ID {job_id}: {e}")
            
        return "N/A"

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan proses crawling beruntun sesuai jumlah halaman."""
        logger.info(f"Starting crawler for '{self.keywords}' in '{self.location}' (Time Filter: {self.time_filter or 'All'}, Target Date: {self.target_date or 'Any'}, Max pages: {max_pages})")
        self.jobs_data = []

        for page in range(max_pages):
            start = page * config.ITEMS_PER_PAGE
            jobs = self.fetch_job_list(start=start)
            
            if not jobs:
                logger.info(f"No more jobs found at page {page + 1}. Ending crawl.")
                break

            logger.info(f"Page {page + 1}: Found {len(jobs)} jobs.")
            
            if fetch_details:
                for idx, job in enumerate(jobs, 1):
                    if job["job_id"] != "N/A":
                        logger.info(f"Fetching details ({idx}/{len(jobs)}) for job ID {job['job_id']}...")
                        job["description"] = self.fetch_job_detail(job["job_id"])
                        self._random_delay()

            self.jobs_data.extend(jobs)
            self._random_delay()

        # Specific Target Date Filter
        if self.target_date:
            logger.info(f"Filtering jobs specifically for posted_date == '{self.target_date}'...")
            self.jobs_data = [j for j in self.jobs_data if j["posted_date"] == self.target_date]

        logger.info(f"Crawling finished. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.JOBS_OUTPUT_DIR, filename_prefix="linkedin_jobs"):
        """Menyimpan data hasil crawling ke format CSV dan JSON."""
        if not self.jobs_data:
            logger.warning("No data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save JSON
        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{filename_prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved JSON output to: {json_path}")

        # Save CSV
        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{filename_prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved CSV output to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="LinkedIn Public Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Python Developer')")
    parser.add_argument("-l", "--location", type=str, default=config.DEFAULT_LOCATION, help="Lokasi pencarian (cth: 'Indonesia' atau 'Jakarta')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman yang akan dikumpulkan")
    parser.add_argument("-t", "--time-filter", type=str, choices=["24h", "1w", "1m"], help="Filter waktu posting LinkedIn (24h = 24 jam terakhir, 1w = 1 minggu terakhir, 1m = 1 bulan terakhir)")
    parser.add_argument("--date", type=str, help="Filter spesifik berdasarkan tanggal tayang YYYY-MM-DD (misal: '2026-08-03')")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("-o", "--output-dir", type=str, default=config.JOBS_OUTPUT_DIR, help="Direktori tujuan penyimpanan hasil crawling")

    args = parser.parse_args()

    crawler = LinkedInJobCrawler(
        keywords=args.keywords, 
        location=args.location, 
        time_filter=args.time_filter, 
        target_date=args.date
    )
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()


