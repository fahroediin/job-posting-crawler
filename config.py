import os

# Base & Specific Output Directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
JOBS_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "jobs")
POSTS_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "posts")
GLINTS_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "glints")
JOBSTREET_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "jobstreet")
INDEED_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "indeed")
KALIBRR_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "kalibrr")
DEALLS_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "dealls")
KITALULUS_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "kitalulus")
KARIRHUB_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "karirhub")
KUPU_OUTPUT_DIR = os.path.join(OUTPUT_DIR, "kupu")



# Default Search Parameters
DEFAULT_KEYWORDS = "Business Analyst"
DEFAULT_LOCATION = "Indonesia"

# Crawling Limits & Delay Settings (to prevent rate limits)
MAX_PAGES = 5
ITEMS_PER_PAGE = 25  # LinkedIn public job endpoint returns 25 items per request
MIN_DELAY_SEC = 2.0
MAX_DELAY_SEC = 5.0

# HTTP Request Settings
DEFAULT_TIMEOUT_SEC = 15
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,id;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

# Time Posted Filter Mapping (LinkedIn f_TPR parameter)
TIME_POSTED_MAP = {
    "24h": "r86400",    # Past 24 hours
    "day": "r86400",
    "1w": "r604800",    # Past week
    "week": "r604800",
    "1m": "r2592000",   # Past month
    "month": "r2592000"
}

# User Posts Crawler Settings (Playwright)
LI_AT_COOKIE = os.environ.get("LI_AT_COOKIE", "")
PLAYWRIGHT_HEADLESS = True
MAX_SCROLLS = 10
SCROLL_PAUSE_SEC = 3.0

# Platform yang dinonaktifkan sementara (nama -> alasan). Hapus barisnya untuk mengaktifkan lagi.
DISABLED_PLATFORMS = {
    "indeed": "diblokir verifikasi Cloudflare (dicek 2026-12-25)",
    "kupu": "situs kupu.id mati: sertifikat kedaluwarsa dan server 502 (dicek 2026-12-25)",
}

# Output Settings
SAVE_JSON = True
SAVE_CSV = True


