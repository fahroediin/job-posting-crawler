#!/usr/bin/env python3
"""
KitaLulus Job Crawler Script (Playwright)
---------------------------------------
Script Python untuk melakukan crawling lowongan pekerjaan di platform KitaLulus (kitalulus.com).
Menggunakan Playwright untuk mendukung rendering dynamic React Single Page Application (SPA).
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
from job_filters import title_matches

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def parse_card_text(text, default_location="N/A"):
    """Mengurai teks kartu: judul, perusahaan, [Dipromosikan], lokasi, pendidikan, gaji, waktu tayang."""
    lines = [l.replace("\xa0", " ").strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return None

    promoted = "Dipromosikan" in lines
    lines = [l for l in lines if l != "Dipromosikan"]
    salary = next((l for l in lines[2:] if l.startswith("Rp") or "Dinegosiasikan" in l), "N/A")
    last = lines[-1]
    has_posted = len(lines) > 3 and last != salary and not last.startswith("Minimal")

    return {
        "title": lines[0],
        "company": lines[1] if len(lines) > 1 else "N/A",
        "location": lines[2] if len(lines) > 2 else default_location,
        "salary": salary,
        "posted_text": last if has_posted else "N/A",
        "promoted": promoted,
    }


class KitaLulusCrawler:
    """Crawler class berbasis Playwright untuk KitaLulus."""

    BASE_URL = "https://www.kitalulus.com/lowongan"
    IS_RECOMMENDATION_JS = """link => {
        const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        while (texts.nextNode()) {
            if (texts.currentNode.textContent.trim() === 'Mungkin Kamu Tertarik') {
                return !!(texts.currentNode.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING);
            }
        }
        return false;
    }"""

    def __init__(self, keywords=config.DEFAULT_KEYWORDS, location="Jakarta", headless=config.PLAYWRIGHT_HEADLESS):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.jobs_data = []
        self.error = None

    def crawl(self, max_pages=config.MAX_PAGES, fetch_details=False):
        """Menjalankan Playwright untuk scraping lowongan KitaLulus."""
        encoded_kw = quote(self.keywords)
        encoded_loc = quote(self.location)
        target_url = f"{self.BASE_URL}?sortBy=isHighlighted&keyword={encoded_kw}&location={encoded_loc}"
        logger.info(f"Starting KitaLulus crawler for '{self.keywords}' in '{self.location}' (Headless: {self.headless})...")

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
                page.wait_for_timeout(5000)

                # Scroll to load dynamic list items
                scroll_count = min(max_pages * 3, 10)
                for _ in range(scroll_count):
                    page.evaluate("window.scrollBy(0, 1000)")
                    time.sleep(1.2)

                job_links = page.query_selector_all("a[href*='/lowongan/detail/']")
                if not job_links:
                    self.error = f"tidak ada kartu lowongan di halaman '{page.title()}'"

                # Buang lowongan di bagian rekomendasi ("Mungkin Kamu Tertarik"): bukan hasil pencarian
                job_links = [a for a in job_links if not a.evaluate(self.IS_RECOMMENDATION_JS)]
                logger.info(f"Found {len(job_links)} job links on KitaLulus.")

                seen_urls = set()
                for idx, a in enumerate(job_links, 1):
                    try:
                        href = a.get_attribute("href") or ""
                        if not href or "/lowongan/detail/" not in href:
                            continue

                        clean_href = href.split("?")[0]
                        job_url = f"https://www.kitalulus.com{clean_href}" if clean_href.startswith("/") else clean_href

                        if job_url in seen_urls:
                            continue
                        seen_urls.add(job_url)

                        job_id = clean_href.split("/")[-1]

                        card = parse_card_text(a.inner_text(), self.location)
                        if not card:
                            continue
                        # Iklan berbayar ikut tampil walau tidak sesuai kata kunci
                        if card["promoted"] and not title_matches(card["title"], self.keywords):
                            continue

                        description = "N/A"
                        if fetch_details and job_url.startswith("http"):
                            try:
                                logger.info(f"Fetching detail ({len(self.jobs_data)+1}) for KitaLulus job ID: {job_id}...")
                                detail_page = context.new_page()
                                detail_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
                                detail_page.wait_for_timeout(2500)

                                full_body = detail_page.inner_text("body").strip()
                                if "Deskripsi Pekerjaan" in full_body:
                                    description = "Deskripsi Pekerjaan" + full_body.split("Deskripsi Pekerjaan")[-1].split("Bantu kami berkembang")[0].strip()
                                elif "Persyaratan" in full_body:
                                    description = "Persyaratan" + full_body.split("Persyaratan")[-1].split("Bantu kami berkembang")[0].strip()
                                else:
                                    description = full_body[:1000]

                                detail_page.close()
                            except Exception as d_err:
                                logger.debug(f"Error fetching detail for {job_url}: {d_err}")


                        self.jobs_data.append({
                            "platform": "KitaLulus",
                            "job_id": job_id,
                            "title": card["title"],
                            "company": card["company"],
                            "location": card["location"],
                            "salary": card["salary"],
                            "posted_date": datetime.now().strftime("%Y-%m-%d"),
                            "posted_text": card["posted_text"],
                            "job_url": job_url,
                            "description": description
                        })
                    except Exception as parse_err:
                        logger.debug(f"Error parsing KitaLulus card #{idx}: {parse_err}")
                        continue

            except Exception as e:
                logger.error(f"Error during KitaLulus Playwright execution: {e}")
                self.error = str(e).splitlines()[0]
            finally:
                browser.close()

        logger.info(f"Finished KitaLulus crawling. Total jobs collected: {len(self.jobs_data)}")
        return self.jobs_data

    def save_data(self, output_dir=config.KITALULUS_OUTPUT_DIR):
        """Menyimpan data ke format JSON dan CSV."""
        if not self.jobs_data:
            logger.warning("No KitaLulus data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = "kitalulus_jobs"

        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.jobs_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved KitaLulus JSON to: {json_path}")

        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved KitaLulus CSV to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="KitaLulus Job Crawler CLI")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Jakarta", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-p", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman yang akan dikumpulkan")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser")
    parser.add_argument("-o", "--output-dir", type=str, default=config.KITALULUS_OUTPUT_DIR, help="Direktori penyimpanan hasil")

    args = parser.parse_args()

    crawler = KitaLulusCrawler(keywords=args.keywords, location=args.location, headless=not args.headful)
    crawler.crawl(max_pages=args.pages, fetch_details=args.details)
    crawler.save_data(output_dir=args.output_dir)


if __name__ == "__main__":
    main()
