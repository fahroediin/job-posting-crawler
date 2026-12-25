#!/usr/bin/env python3
"""
LinkedIn User Posts Crawler Script (Playwright)
-----------------------------------------------
Script Python untuk mengambil postingan (feed/activity) dari profil LinkedIn spesifik.
Menggunakan Playwright dengan autentikasi cookie `li_at` atau storage state `auth_state.json`.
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
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class LinkedInUserPostsCrawler:
    """Crawler class berbasis Playwright untuk postingan profil LinkedIn."""

    BASE_PROFILE_URL = "https://www.linkedin.com/in/{username}/recent-activity/all/"
    STATE_FILE = "auth_state.json"

    def __init__(self, username=None, li_at_cookie=None, jsessionid=None, headless=config.PLAYWRIGHT_HEADLESS, state_file=STATE_FILE):
        if username and "linkedin.com/in/" in username:
            username = username.split("linkedin.com/in/")[1].strip("/").split("/")[0]
        
        self.username = username
        self.li_at_cookie = li_at_cookie or config.LI_AT_COOKIE or os.environ.get("LI_AT_COOKIE", "")
        self.jsessionid = jsessionid or os.environ.get("JSESSIONID", "")
        self.headless = headless
        self.state_file = state_file
        self.posts_data = []
        self.error = None

    @staticmethod
    def interactive_login(state_file=STATE_FILE):
        """Buka browser secara visual untuk login LinkedIn satu kali dan simpan auth_state.json."""
        logger.info("Opening browser for interactive LinkedIn login...")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            page.goto("https://www.linkedin.com/login")
            logger.info("Silakan login di jendela browser yang terbuka. Skrip menunggu hingga login selesai...")
            
            for _ in range(90):
                time.sleep(1.5)
                try:
                    current_url = page.url
                    cookies = context.cookies()
                    has_li_at = any(c.get("name") == "li_at" and c.get("value") for c in cookies)
                    
                    if has_li_at and "login" not in current_url and "signup" not in current_url:
                        logger.info("Login berhasil terdeteksi (Cookie sesi li_at terkonfirmasi)!")
                        time.sleep(2)
                        break
                except Exception:
                    pass
            
            context.storage_state(path=state_file)
            logger.info(f"Sesi login telah berhasil disimpan ke: {state_file}")
            browser.close()

    def crawl(self, max_scrolls=config.MAX_SCROLLS):
        """Menjalankan Playwright untuk membuka halaman aktivitas user dan melakukan scroll."""
        target_urls = [
            f"https://www.linkedin.com/in/{self.username}/recent-activity/all/",
            f"https://www.linkedin.com/in/{self.username}/recent-activity/shares/",
            f"https://www.linkedin.com/in/{self.username}/recent-activity/posts/",
            f"https://www.linkedin.com/in/{self.username}/"
        ]

        with sync_playwright() as p:
            logger.info(f"Launching Playwright Chromium (Headless: {self.headless})...")
            browser = p.chromium.launch(
                headless=self.headless,
                args=[
                    "--no-sandbox", 
                    "--disable-setuid-sandbox", 
                    "--disable-blink-features=AutomationControlled"
                ]
            )
            
            # Load storage_state.json if available
            has_state = os.path.exists(self.state_file)
            if has_state:
                logger.info(f"Loading session from storage state file: '{self.state_file}'...")
                context = browser.new_context(
                    storage_state=self.state_file,
                    viewport={"width": 1280, "height": 800},
                    user_agent=config.DEFAULT_HEADERS["User-Agent"]
                )
            else:
                context = browser.new_context(
                    viewport={"width": 1280, "height": 800},
                    user_agent=config.DEFAULT_HEADERS["User-Agent"]
                )

                if self.li_at_cookie:
                    logger.info("Injecting 'li_at' session cookie into browser context...")
                    context.add_cookies([
                        {
                            "name": "li_at",
                            "value": self.li_at_cookie,
                            "domain": ".www.linkedin.com",
                            "path": "/"
                        },
                        {
                            "name": "li_at",
                            "value": self.li_at_cookie,
                            "domain": ".linkedin.com",
                            "path": "/"
                        }
                    ])

            page = context.new_page()

            try:
                loaded_url = None
                for target_url in target_urls:
                    logger.info(f"Navigating to candidate URL: {target_url}...")
                    try:
                        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                        page.wait_for_timeout(3500)
                    except Exception as goto_err:
                        logger.warning(f"Goto warning on {target_url}: {goto_err}")
                        continue

                    if any(wall in page.url for wall in ("login", "signup", "checkpoint", "authwall")):
                        self.error = "sesi LinkedIn ditolak; login ulang dengan: python linkedin_posts_crawler.py --login"
                        logger.error(f"Redirected to auth wall on {target_url}: {self.error}")
                        return self.posts_data
                    
                    # Check if post cards exist on this candidate URL
                    card_count = page.locator("div.feed-shared-update-v2, div.occludable-update, div[data-urn*='activity'], div.update-outlet").count()
                    if card_count > 0:
                        loaded_url = target_url
                        logger.info(f"Successfully loaded activity page ({card_count} post cards found): {loaded_url}")
                        break
                    else:
                        logger.warning(f"No post cards found on {target_url}, trying next candidate...")

                if not loaded_url:
                    # If no URL yielded cards immediately, fall back to the main activity URL
                    loaded_url = target_urls[0]
                    logger.info(f"Using default target URL for scrolling: {loaded_url}")
                    page.goto(loaded_url, wait_until="domcontentloaded", timeout=25000)
                    page.wait_for_timeout(3500)



                # Wait specifically for post cards to render in DOM
                try:
                    logger.info("Waiting for post cards (div.feed-shared-update-v2) to render...")
                    page.wait_for_selector("div.feed-shared-update-v2, div.occludable-update", timeout=15000)
                except Exception as wait_err:
                    logger.warning(f"Wait for post cards timeout: {wait_err}")

                logger.info(f"Performing auto-scroll for '{self.username}'...")
                last_height = 0
                for scroll_idx in range(1, max_scrolls + 1):
                    logger.info(f"Scrolling ({scroll_idx}/{max_scrolls})...")
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    
                    scroll_pause = random.uniform(config.SCROLL_PAUSE_SEC - 0.5, config.SCROLL_PAUSE_SEC + 1.0)
                    time.sleep(scroll_pause)

                    # Click 'Show more' button if present
                    try:
                        show_more_btn = page.query_selector("button.scaffold-finite-scroll__load-button, button:has-text('Show more')")
                        if show_more_btn and show_more_btn.is_visible():
                            logger.info("Clicking 'Show more activity' button...")
                            show_more_btn.click()
                            time.sleep(2.5)
                    except Exception:
                        pass

                    new_height = page.evaluate("document.body.scrollHeight")
                    if new_height == last_height and scroll_idx > 3:
                        logger.info("Reached end of page activity feed.")
                        break
                    last_height = new_height

                logger.info("Extracting posts data from page DOM...")
                self.posts_data = self._extract_posts_from_page(page)

            except Exception as e:
                logger.error(f"Error during Playwright execution: {e}")
            finally:
                browser.close()

        logger.info(f"Finished crawling posts for '{self.username}'. Total posts extracted: {len(self.posts_data)}")
        return self.posts_data

    def _extract_posts_from_page(self, page):
        """Mengekstrak data postingan dari elemen DOM halaman dengan filter bebas duplikat."""
        posts = []
        seen_texts = set()
        
        post_elements = page.query_selector_all("div.feed-shared-update-v2, div.occludable-update")
        logger.info(f"Found {len(post_elements)} post container elements.")


        ignored_words = ["see who you know in common", "get introduced", "contact ", "join now to see", "people also viewed"]

        for idx, elem in enumerate(post_elements, 1):
            try:
                # Text Content
                text_elem = elem.query_selector("div.feed-shared-update-v2__description, span.break-words, div.update-components-text, div.feed-shared-inline-show-more-text")
                content_text = text_elem.inner_text().strip() if text_elem else ""

                if not content_text or len(content_text) < 25:
                    continue  # Skip empty or short UI noise

                # Skip non-post widget text
                lower_text = content_text.lower()
                if any(w in lower_text for w in ignored_words):
                    continue

                # Deduplication by first 80 characters of text content
                snippet = content_text[:80].strip()
                if snippet in seen_texts:
                    continue

                # Post URN / ID
                urn = elem.get_attribute("data-urn") or f"post_{idx}"

                # Author Name
                author_elem = elem.query_selector("span.feed-shared-actor__title, span.update-components-actor__title")
                author = author_elem.inner_text().strip() if author_elem else self.username

                # Posted Time
                time_elem = elem.query_selector("span.feed-shared-actor__sub-description, span.update-components-actor__sub-description, time")
                posted_time = time_elem.inner_text().strip() if time_elem else "N/A"

                # Reactions Count
                reactions_elem = elem.query_selector("span.social-details-social-counts__reactions-count, button.social-details-social-counts__count-value")
                reactions_count = reactions_elem.inner_text().strip() if reactions_elem else "0"

                # Comments Count
                comments_elem = elem.query_selector("li.social-details-social-counts__comments, button:has-text('comment')")
                comments_count = comments_elem.inner_text().strip() if comments_elem else "0"

                # Post URL
                link_elem = elem.query_selector("a.app-aware-link[href*='activity'], a[href*='urn:li:activity']")
                post_url = link_elem.get_attribute("href").split("?")[0] if link_elem else f"https://www.linkedin.com/in/{self.username}"

                # Media URLs (Images/Videos)
                media_elems = elem.query_selector_all("img.ivm-view-attr__img--centered, img.feed-shared-image__image")
                media_urls = [m.get_attribute("src") for m in media_elems if m.get_attribute("src")]

                seen_texts.add(snippet)

                posts.append({
                    "post_id": urn,
                    "author": author,
                    "target_username": self.username,
                    "posted_time": posted_time,
                    "content_text": content_text,
                    "reactions_count": reactions_count,
                    "comments_count": comments_count,
                    "media_urls": ", ".join(media_urls) if media_urls else "None",
                    "post_url": post_url
                })
            except Exception as e:
                logger.debug(f"Error parsing post element #{idx}: {e}")
                continue

        return posts


    def save_data(self, output_dir=config.POSTS_OUTPUT_DIR):
        """Menyimpan data hasil crawling postingan ke file JSON dan CSV."""
        if not self.posts_data:
            logger.warning("No posts data to save.")
            return

        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        prefix = f"linkedin_posts_{self.username}"

        # Save JSON
        if config.SAVE_JSON:
            json_path = os.path.join(output_dir, f"{prefix}_{timestamp}.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(self.posts_data, f, ensure_ascii=False, indent=4)
            logger.info(f"Saved JSON output to: {json_path}")

        # Save CSV
        if config.SAVE_CSV:
            csv_path = os.path.join(output_dir, f"{prefix}_{timestamp}.csv")
            df = pd.DataFrame(self.jobs_data if hasattr(self, 'jobs_data') else self.posts_data)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            logger.info(f"Saved CSV output to: {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="LinkedIn User Posts Crawler (Playwright)")
    parser.add_argument("-u", "--username", type=str, help="Username profil LinkedIn atau URL profil (cth: 'satyanadella' atau 'https://www.linkedin.com/in/satyanadella/')")
    parser.add_argument("-c", "--cookie", type=str, help="Token cookie 'li_at' dari browser LinkedIn")
    parser.add_argument("-j", "--jsessionid", type=str, help="Token cookie 'JSESSIONID' dari browser LinkedIn (opsional, cth: 'ajax:123456...')")
    parser.add_argument("-s", "--scrolls", type=int, default=config.MAX_SCROLLS, help="Jumlah kali auto-scroll untuk memuat postingan lama")
    parser.add_argument("--headful", action="store_true", help="Tampilkan jendela browser (non-headless mode)")
    parser.add_argument("--login", action="store_true", help="Buka browser interaktif untuk login LinkedIn satu kali dan simpan sesi ke auth_state.json")
    parser.add_argument("-o", "--output-dir", type=str, default=config.POSTS_OUTPUT_DIR, help="Direktori tujuan penyimpanan hasil crawling postingan")

    args = parser.parse_args()

    if args.login:
        LinkedInUserPostsCrawler.interactive_login()
        if not args.username:
            return

    if not args.username:
        parser.error("Username (-u / --username) diperlukan jika tidak menjalankan mode --login saja.")

    crawler = LinkedInUserPostsCrawler(
        username=args.username,
        li_at_cookie=args.cookie,
        jsessionid=args.jsessionid,
        headless=not args.headful
    )
    crawler.crawl(max_scrolls=args.scrolls)
    crawler.save_data(output_dir=args.output_dir)
    if crawler.error:
        sys.exit(1)


if __name__ == "__main__":
    main()
