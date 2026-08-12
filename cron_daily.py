#!/usr/bin/env python3
"""
Daily Cron Crawler Executable Script
------------------------------------
Script ini dirancang untuk dijalankan secara otomatis via Cron Job (Linux/VPS)
atau Windows Task Scheduler setiap hari.
Menjalankan multi_job_crawler untuk seluruh platform yang dikonfigurasi dan
menyimpan log ke folder `logs/`.
"""

import os
import sys
import logging
from datetime import datetime

# Path setup
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import config
from multi_job_crawler import run_multi_crawler, PLATFORM_MAP

# Ensure logs directory exists
LOGS_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOGS_DIR, exist_ok=True)

log_filename = os.path.join(LOGS_DIR, f"cron_{datetime.now().strftime('%Y%m%d')}.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_filename, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("DailyCronCrawler")


def run_daily_crawl():
    logger.info("==================================================")
    logger.info(f"STARTING DAILY CRON CRAWL JOB: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("==================================================")

    # Keywords & Configs (can be overridden via environment variables)
    keywords = os.environ.get("CRAWLER_KEYWORDS", config.DEFAULT_KEYWORDS)
    location = os.environ.get("CRAWLER_LOCATION", config.DEFAULT_LOCATION)
    pages = int(os.environ.get("CRAWLER_PAGES", config.MAX_PAGES))
    details = os.environ.get("CRAWLER_DETAILS", "true").lower() == "true"
    platforms = list(PLATFORM_MAP.keys())

    logger.info(f"Platforms: {', '.join(platforms)}")
    logger.info(f"Keywords: {keywords} | Location: {location} | Pages: {pages} | Details: {details}")

    try:
        jobs = run_multi_crawler(
            platforms=platforms,
            keywords=keywords,
            location=location,
            pages=pages,
            details=details,
            headful=False
        )
        logger.info(f"Daily crawl completed successfully. Total jobs collected: {len(jobs)}")
    except Exception as err:
        logger.error(f"Error executing daily crawl job: {err}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    run_daily_crawl()
