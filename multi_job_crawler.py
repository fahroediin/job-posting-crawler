#!/usr/bin/env python3
"""
Multi-Platform Job Crawlers Unified CLI Orchestrator
--------------------------------------------------
Script CLI utama untuk menjalankan crawling lowongan pekerjaan di berbagai platform sekaligus:
LinkedIn, Glints, Jobstreet, Indeed, Kalibrr, Dealls, KitaLulus, Karirhub Kemnaker, dan Kupu.
"""

import os
import sys
import glob
import json
import argparse
import logging
from datetime import datetime

import pandas as pd

import config
from linkedin_crawler import LinkedInJobCrawler
from glints_crawler import GlintsJobCrawler
from jobstreet_crawler import JobstreetCrawler
from kalibrr_crawler import KalibrrCrawler
from indeed_crawler import IndeedJobCrawler
from dealls_crawler import DeallsJobCrawler
from kitalulus_crawler import KitaLulusCrawler
from karirhub_crawler import KarirhubCrawler
from kupu_crawler import KupuJobCrawler

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

ALL_PLATFORMS = {
    "linkedin": LinkedInJobCrawler,
    "glints": GlintsJobCrawler,
    "jobstreet": JobstreetCrawler,
    "kalibrr": KalibrrCrawler,
    "indeed": IndeedJobCrawler,
    "dealls": DeallsJobCrawler,
    "kitalulus": KitaLulusCrawler,
    "karirhub": KarirhubCrawler,
    "kupu": KupuJobCrawler
}

# Hanya platform aktif; dipakai juga oleh app.py dan cron_daily.py
PLATFORM_MAP = {name: cls for name, cls in ALL_PLATFORMS.items() if name not in config.DISABLED_PLATFORMS}


def run_multi_crawler(platforms, keywords, location, pages, details, time_filter=None, headful=False, progress_callback=None):
    """Menjalankan crawler untuk daftar platform yang dipilih dengan dukungan progress callback."""
    all_combined_jobs = []
    summary = []

    logger.info("=" * 65)
    logger.info(f"STARTING MULTI-PLATFORM JOB CRAWLER FOR: {', '.join(p.upper() for p in platforms)}")
    logger.info(f"Keywords: '{keywords}' | Location: '{location}' | Pages: {pages} | Details: {details}")
    logger.info("=" * 65)

    for platform_name in platforms:
        disabled_reason = config.DISABLED_PLATFORMS.get(platform_name.lower())
        if disabled_reason:
            logger.warning(f"Platform '{platform_name}' dinonaktifkan: {disabled_reason}. Dilewati.")
            summary.append((platform_name, "disabled", 0, disabled_reason))
            if progress_callback:
                progress_callback(platform_name, "error", 0, f"{platform_name.upper()} dinonaktifkan: {disabled_reason}")
            continue

        crawler_cls = PLATFORM_MAP.get(platform_name.lower())
        if not crawler_cls:
            logger.warning(f"Unknown platform '{platform_name}'. Skipping...")
            if progress_callback:
                progress_callback(platform_name, "error", 0, f"Platform '{platform_name}' tidak dikenal. Dilewati.")
            continue

        logger.info(f"\n>>> Running Crawler for [{platform_name.upper()}] <<<")
        if progress_callback:
            progress_callback(platform_name, "start", 0, f"Memulai crawling platform {platform_name.upper()}...")

        try:
            # Instantiate crawler
            if platform_name in ["linkedin"]:
                crawler = crawler_cls(keywords=keywords, location=location, time_filter=time_filter)
            elif platform_name in ["glints", "indeed", "dealls", "kupu"]:
                crawler = crawler_cls(keywords=keywords, location=location, headless=not headful)
            else:
                crawler = crawler_cls(keywords=keywords, location=location)

            jobs = crawler.crawl(max_pages=pages, fetch_details=details)
            crawler.save_data()
            all_combined_jobs.extend(jobs)

            # Crawler menangkap error-nya sendiri, jadi 0 lowongan perlu dibedakan dari kegagalan
            error = getattr(crawler, "error", None)
            if jobs:
                status, msg = "success", f"Selesai {platform_name.upper()}: berhasil mengambil {len(jobs)} lowongan."
            elif error:
                status, msg = "error", f"Gagal {platform_name.upper()}: {error}"
            else:
                status, msg = "empty", f"Selesai {platform_name.upper()}: tidak ada lowongan yang cocok."
            summary.append((platform_name, status, len(jobs), error or ""))
            if progress_callback:
                progress_callback(platform_name, status, len(jobs), msg)

        except Exception as err:
            logger.error(f"Error running crawler for {platform_name}: {err}")
            summary.append((platform_name, "error", 0, str(err).splitlines()[0] if str(err) else type(err).__name__))
            if progress_callback:
                progress_callback(platform_name, "error", 0, f"Gagal {platform_name.upper()}: {err}")

    logger.info("=" * 65)
    logger.info(f"ALL PLATFORMS FINISHED. Total combined jobs collected: {len(all_combined_jobs)}")
    for name, status, count, note in summary:
        logger.info(f"  {name:<10} {status:<9} {count:>4}  {note}")
    logger.info("=" * 65)

    # Save combined output (merged & deduplicated with existing today files)
    if all_combined_jobs:
        output_dir = os.path.join(config.OUTPUT_DIR, "combined")
        os.makedirs(output_dir, exist_ok=True)

        now = datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        today_str = now.strftime("%Y%m%d")
        today_prefix = f"all_jobs_{today_str}"

        # Load existing jobs from today's previous runs
        existing_jobs = []
        today_files = sorted(glob.glob(os.path.join(output_dir, f"{today_prefix}_*.json")), reverse=True)
        for t_file in today_files:
            try:
                with open(t_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        existing_jobs.extend(data)
            except Exception as e:
                logger.warning(f"Failed to read existing today file {t_file}: {e}")

        # Deduplicate jobs: new jobs first, then existing jobs from earlier today
        seen_keys = set()
        final_jobs = []

        for job in all_combined_jobs:
            plat = str(job.get("platform", "")).strip().lower()
            j_id = str(job.get("job_id", "") or "").strip()
            j_url = str(job.get("job_url", "") or "").strip()
            j_title = str(job.get("title", "") or "").strip().lower()
            j_comp = str(job.get("company", "") or "").strip().lower()

            key = (plat, j_id if j_id else j_url if j_url else f"{j_title}_{j_comp}")
            if key not in seen_keys and key != ("", ""):
                seen_keys.add(key)
                final_jobs.append(job)

        for job in existing_jobs:
            plat = str(job.get("platform", "")).strip().lower()
            j_id = str(job.get("job_id", "") or "").strip()
            j_url = str(job.get("job_url", "") or "").strip()
            j_title = str(job.get("title", "") or "").strip().lower()
            j_comp = str(job.get("company", "") or "").strip().lower()

            key = (plat, j_id if j_id else j_url if j_url else f"{j_title}_{j_comp}")
            if key not in seen_keys and key != ("", ""):
                seen_keys.add(key)
                final_jobs.append(job)

        json_path = os.path.join(output_dir, f"all_jobs_{timestamp}.json")
        csv_path = os.path.join(output_dir, f"all_jobs_{timestamp}.csv")

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(final_jobs, f, ensure_ascii=False, indent=4)
        logger.info(f"Saved combined JSON to: {json_path} (Total accumulated: {len(final_jobs)} jobs)")

        df = pd.DataFrame(final_jobs)
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        logger.info(f"Saved combined CSV to: {csv_path}")

        return final_jobs

    return all_combined_jobs


def main():
    parser = argparse.ArgumentParser(description="Multi-Platform Job Crawlers Unified CLI")
    parser.add_argument(
        "-p", "--platforms", nargs="+",
        choices=list(ALL_PLATFORMS.keys()),
        help="Pilih satu atau beberapa platform yang akan dikumpulkan (cth: -p linkedin glints jobstreet)"
    )
    parser.add_argument("--all", action="store_true", help="Jalankan crawling untuk seluruh platform aktif sekaligus")
    parser.add_argument("-k", "--keywords", type=str, default=config.DEFAULT_KEYWORDS, help="Kata kunci pencarian (cth: 'Business Analyst')")
    parser.add_argument("-l", "--location", type=str, default="Jakarta", help="Lokasi pencarian (cth: 'Jakarta' atau 'Indonesia')")
    parser.add_argument("-pg", "--pages", type=int, default=config.MAX_PAGES, help="Jumlah halaman per platform")
    parser.add_argument("-t", "--time-filter", type=str, choices=["24h", "1w", "1m"], help="Filter waktu tayang (untuk platform yang mendukung)")
    parser.add_argument("-d", "--details", action="store_true", help="Ambil deskripsi detail setiap pekerjaan")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser (untuk Playwright crawlers)")

    args = parser.parse_args()

    if args.all:
        selected_platforms = list(PLATFORM_MAP.keys())
    elif args.platforms:
        selected_platforms = args.platforms
    else:
        parser.error("Harap tentukan minimal satu platform via -p/--platforms atau gunakan opsi --all.")

    run_multi_crawler(
        platforms=selected_platforms,
        keywords=args.keywords,
        location=args.location,
        pages=args.pages,
        details=args.details,
        time_filter=args.time_filter,
        headful=args.headful
    )


if __name__ == "__main__":
    main()
