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


def parse_card_text(text, default_location="N/A"):
    """Mengurai teks kartu: judul, perusahaan, tipe kerja, lokasi, pengalaman, gaji."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if len(lines) < 3:
        return None

    return {
        "title": lines[0],
        "company": lines[1],
        "work_type": lines[2],
        "location": next((l for l in lines[3:] if "•" in l), default_location),
        "experience": next((l for l in lines[3:] if l.startswith("Min.")), "N/A"),
        "salary": next((l for l in lines[3:] if l.startswith("Rp") or "Negotiable" in l), "N/A"),
    }


class DeallsJobCrawler:
    """Crawler class berbasis Playwright untuk lowongan pekerjaan di Dealls."""

    BASE_URL = "https://dealls.com/"

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []
        self.error = None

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

                # Tautan detail berpola /loker/<posisi>~<perusahaan>
                cards = page.query_selector_all("a[href*='/loker/'][href*='~']")
                logger.info(f"Found {len(cards)} job cards on Dealls.")
                if not cards:
                    self.error = f"tidak ada kartu lowongan di halaman '{page.title()}'"

                seen_ids = set()
                for idx, card_elem in enumerate(cards, 1):
                    try:
                        href = (card_elem.get_attribute("href") or "").split("?")[0]
                        job_id = href.rstrip("/").split("/")[-1]
                        card = parse_card_text(card_elem.inner_text(), self.location)
                        if not card or job_id in seen_ids:
                            continue
                        seen_ids.add(job_id)

                        job_url = f"https://dealls.com{href}" if href.startswith("/") else href
                        description = (
                            f"Job Title: {card['title']}\nCompany: {card['company']}\nWork Type: {card['work_type']}\n"
                            f"Location: {card['location']}\nExperience: {card['experience']}\nSalary: {card['salary']}"
                        )
                        if fetch_details:
                            description = self._fetch_detail(context, job_url) or description

                        self.jobs_data.append({
                            "platform": "Dealls",
                            "job_id": job_id,
                            "title": card["title"],
                            "company": card["company"],
                            "location": card["location"],
                            "salary": card["salary"],
                            "posted_date": datetime.now().strftime("%Y-%m-%d"),
                            "job_url": job_url,
                            "description": description
                        })
                    except Exception as parse_err:
                        logger.warning(f"Error parsing Dealls card #{idx}: {parse_err}")

            except Exception as e:
                logger.error(f"Error during Dealls Playwright execution: {e}")
                self.error = str(e).splitlines()[0]
            finally:
                browser.close()

        logger.info(f"Finished Dealls crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def _fetch_detail(self, context, job_url):
        """Mengambil deskripsi lengkap dari halaman detail; None bila gagal."""
        detail_page = context.new_page()
        try:
            detail_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
            detail_page.wait_for_timeout(2500)
            body = detail_page.inner_text("body")
            if "Deskripsi Pekerjaan" in body:
                return body.split("Deskripsi Pekerjaan", 1)[1].strip()
        except Exception as e:
            logger.warning(f"Error fetching Dealls detail for {job_url}: {e}")
        finally:
            detail_page.close()
        return None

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
