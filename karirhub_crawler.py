#!/usr/bin/env python3
"""
Karirhub Kemnaker Job Crawler Script (Playwright)
-------------------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di Karirhub Kemnaker (karirhub.kemnaker.go.id).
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

import pandas as pd
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

import config
from job_filters import location_matches, title_matches

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def parse_card(href, title, card_text):
    """Mengurai satu kartu; teksnya: waktu tayang, judul, perusahaan, 'Kisaran Gaji', gaji, ..."""
    href = href.split("?")[0]
    title = title.strip()
    if not href or not title:
        return None

    lines = [l.strip() for l in card_text.splitlines() if l.strip()]
    title_idx = lines.index(title) if title in lines else -1
    salary_idx = lines.index("Kisaran Gaji") + 1 if "Kisaran Gaji" in lines else len(lines)

    return {
        "platform": "Karirhub Kemnaker",
        "job_id": href.split("/")[-1],
        "title": title,
        "company": lines[title_idx + 1] if 0 <= title_idx < len(lines) - 1 else "N/A",
        "location": "N/A",
        "salary": lines[salary_idx] if salary_idx < len(lines) else "N/A",
        "posted_date": datetime.now().strftime("%Y-%m-%d"),
        "posted_text": lines[0] if title_idx > 0 else "N/A",
        "job_url": f"https://karirhub.kemnaker.go.id{href}" if href.startswith("/") else href,
        "description": "N/A",
    }


class KarirhubCrawler:
    """Crawler class berbasis Playwright untuk Karirhub Kemnaker."""

    BASE_URL = "https://karirhub.kemnaker.go.id/lowongan-dalam-negeri/lowongan"
    CARD_LINK = "a[href*='/lowongan-dalam-negeri/lowongan/']"
    # Pencarian situs dilindungi anti-bot, jadi crawler membaca daftar terbaru lalu menyaring judulnya
    LIST_PAGES_PER_PAGE = 3
    MAX_LIST_PAGES = 15
    READ_CARDS_JS = """links => links.map(a => [
        a.getAttribute('href') || '',
        a.innerText,
        (a.closest('div.text-card-foreground') || a.parentElement).innerText,
    ])"""

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Indonesia", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []
        self.error = None

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk crawling lowongan Karirhub Kemnaker."""
        list_pages = min(max_pages * self.LIST_PAGES_PER_PAGE, self.MAX_LIST_PAGES)
        logger.info(f"Starting Karirhub Kemnaker crawler for '{self.keywords}' (Headless: {self.headless})...")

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
                seen_urls = set()
                for page_num in range(1, list_pages + 1):
                    target_url = f"{self.BASE_URL}?page={page_num}"
                    logger.info(f"Navigating to {target_url}...")
                    page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                    try:
                        page.wait_for_selector(self.CARD_LINK, timeout=15000)
                    except PlaywrightTimeoutError:
                        if page_num == 1:
                            self.error = f"tidak ada kartu lowongan di halaman '{page.title()}'"
                        break

                    # Ambil semua kartu dalam satu panggilan: hydration bisa mengganti elemen di tengah pembacaan
                    cards = page.eval_on_selector_all(self.CARD_LINK, self.READ_CARDS_JS)
                    for job in [parse_card(*card) for card in cards]:
                        if not job or job["job_url"] in seen_urls:
                            continue
                        seen_urls.add(job["job_url"])
                        if not title_matches(job["title"], self.keywords):
                            continue

                        # Lokasi hanya ada di halaman detail
                        self._fill_detail(context, job, fetch_details)
                        if job["location"] == "N/A" or location_matches(job["location"], self.location):
                            self.jobs_data.append(job)

                    time.sleep(random.uniform(config.MIN_DELAY_SEC, config.MAX_DELAY_SEC))

                logger.info(f"Scanned {len(seen_urls)} latest Karirhub jobs for title match '{self.keywords}'.")

            except Exception as e:
                logger.error(f"Error during Karirhub Playwright execution: {e}")
                self.error = str(e).splitlines()[0]
            finally:
                browser.close()

        logger.info(f"Finished Karirhub crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    @staticmethod
    def _fill_detail(context, job, fetch_description):
        """Melengkapi lokasi (dan deskripsi bila diminta) dari halaman detail lowongan."""
        detail_page = context.new_page()
        try:
            detail_page.goto(job["job_url"], wait_until="domcontentloaded", timeout=20000)
            detail_page.wait_for_selector("text=Deskripsi Pekerjaan", timeout=15000)
            body = detail_page.inner_text("body")
            lines = [l.strip() for l in body.splitlines() if l.strip()]
            if job["title"] in lines[:-1]:
                job["location"] = lines[lines.index(job["title"]) + 1]
            if fetch_description:
                job["description"] = body.split("Deskripsi Pekerjaan", 1)[1].split("Lihat Profil Perusahaan")[0].strip()
        except Exception as e:
            logger.warning(f"Error fetching Karirhub detail for {job['job_url']}: {e}")
        finally:
            detail_page.close()

    def save_data(self, output_dir=config.KARIRHUB_OUTPUT_DIR):
        """Menyimpan data ke format JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No Karirhub data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "karirhub_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved Karirhub JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved Karirhub CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Karirhub Kemnaker Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Indonesia", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman/batch yang dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.KARIRHUB_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = KarirhubCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
