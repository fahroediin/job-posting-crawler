#!/usr/bin/env python3
"""
Job Posting Crawlers Flask Web Application & API
------------------------------------------------
Provides a web dashboard (Wise-Inspired Design) and REST API to view job crawling results,
browse historical daily runs, inspect job details, and manually trigger new crawls.
"""

import os
import glob
import json
import threading
import logging
from datetime import datetime
from collections import Counter

from flask import Flask, render_template, jsonify, request
from flask_cors import CORS

import config
from multi_job_crawler import run_multi_crawler, PLATFORM_MAP

app = Flask(__name__, template_folder="templates", static_folder="static")
CORS(app)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("WebApp")

COMBINED_DIR = os.path.join(config.OUTPUT_DIR, "combined")

# In-memory status for manual trigger crawls
crawl_status_lock = threading.Lock()
crawl_state = {
    "is_running": False,
    "started_at": None,
    "completed_at": None,
    "status": "idle",  # idle, running, success, error
    "message": "Ready",
    "logs": []
}


def get_all_run_files():
    """Returns sorted list of combined json output files, newest first."""
    if not os.path.exists(COMBINED_DIR):
        return []
    pattern = os.path.join(COMBINED_DIR, "all_jobs_*.json")
    files = sorted(glob.glob(pattern), reverse=True)
    results = []

    for idx, filepath in enumerate(files):
        filename = os.path.basename(filepath)
        size_bytes = os.path.getsize(filepath)

        # Parse timestamp from filename: all_jobs_YYYYMMDD_HHMMSS.json
        parts = filename.replace("all_jobs_", "").replace(".json", "").split("_")
        formatted_date = filename
        if len(parts) == 2 and len(parts[0]) == 8 and len(parts[1]) == 6:
            d_str, t_str = parts[0], parts[1]
            formatted_date = f"{d_str[:4]}-{d_str[4:6]}-{d_str[6:]} {t_str[:2]}:{t_str[2:4]}:{t_str[4:]}"

        # Quick count of jobs inside
        job_count = 0
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                job_count = len(data) if isinstance(data, list) else 0
        except Exception:
            pass

        results.append({
            "filename": filename,
            "filepath": filepath,
            "formatted_date": formatted_date,
            "job_count": job_count,
            "size_kb": round(size_bytes / 1024, 1),
            "is_latest": idx == 0
        })

    return results


def load_jobs_from_file(filename=None):
    """Loads jobs array from specified filename or latest combined JSON."""
    all_runs = get_all_run_files()
    if not all_runs:
        return [], None

    target_filepath = None
    target_filename = None

    if filename and filename != "latest":
        for run in all_runs:
            if run["filename"] == filename:
                target_filepath = run["filepath"]
                target_filename = run["filename"]
                break

    if not target_filepath and all_runs:
        target_filepath = all_runs[0]["filepath"]
        target_filename = all_runs[0]["filename"]

    if not target_filepath or not os.path.exists(target_filepath):
        return [], None

    try:
        with open(target_filepath, "r", encoding="utf-8") as f:
            jobs = json.load(f)
            return jobs, target_filename
    except Exception as err:
        logger.error(f"Error reading JSON file {target_filepath}: {err}")
        return [], None


# -------------------------------------------------------------------
# ROUTES & API ENDPOINTS
# -------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/runs", methods=["GET"])
def api_runs():
    runs = get_all_run_files()
    return jsonify({"success": True, "runs": runs})


@app.route("/api/jobs", methods=["GET"])
def api_jobs():
    file_param = request.args.get("file", "latest")
    search_query = request.args.get("search", "").strip().lower()
    platform_filter = request.args.get("platform", "").strip().lower()
    location_filter = request.args.get("location", "").strip().lower()
    date_filter = request.args.get("date_filter", "all").strip().lower()
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 12))

    jobs, loaded_filename = load_jobs_from_file(file_param)

    # Filter logic
    filtered = []
    today_str = datetime.now().strftime("%Y-%m-%d")

    for job in jobs:
        # Platform filter
        if platform_filter and platform_filter != "all":
            job_plat = str(job.get("platform", "")).lower()
            if platform_filter not in job_plat:
                continue

        # Location filter
        if location_filter:
            job_loc = str(job.get("location", "")).lower()
            if location_filter not in job_loc:
                continue

        # Date filter logic
        if date_filter and date_filter != "all":
            job_date = str(job.get("posted_date", "")).strip()
            job_text = str(job.get("posted_text", "")).lower()

            if date_filter in ["today", "24h", "day"]:
                # Match today's YYYY-MM-DD date or relative time text like "2 hours ago", "1 hari", etc.
                if job_date != today_str and not any(term in job_text for term in ["hour", "jam", "minute", "menit", "today", "hari ini"]):
                    continue

        # Search query filter (matches title, company, location, or description)
        if search_query:
            title = str(job.get("title", "")).lower()
            company = str(job.get("company", "")).lower()
            location = str(job.get("location", "")).lower()
            desc = str(job.get("description", "")).lower()

            if (search_query not in title and
                search_query not in company and
                search_query not in location and
                search_query not in desc):
                continue

        filtered.append(job)

    # Pagination
    total_items = len(filtered)
    total_pages = (total_items + per_page - 1) // per_page if per_page > 0 else 1
    page = max(1, min(page, total_pages)) if total_pages > 0 else 1

    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    paginated_jobs = filtered[start_idx:end_idx]

    return jsonify({
        "success": True,
        "filename": loaded_filename,
        "total_jobs": len(jobs),
        "total_filtered": total_items,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "jobs": paginated_jobs
    })


@app.route("/api/stats", methods=["GET"])
def api_stats():
    file_param = request.args.get("file", "latest")
    jobs, loaded_filename = load_jobs_from_file(file_param)

    if not jobs:
        return jsonify({
            "success": True,
            "filename": loaded_filename,
            "total_jobs": 0,
            "platform_breakdown": {},
            "top_companies": [],
            "top_locations": [],
            "available_platforms": list(PLATFORM_MAP.keys())
        })

    platform_counter = Counter()
    company_counter = Counter()
    location_counter = Counter()

    for job in jobs:
        plat = job.get("platform", "Unknown")
        platform_counter[plat] += 1

        comp = job.get("company", "Unknown").strip()
        if comp and comp != "Unknown":
            company_counter[comp] += 1

        loc = job.get("location", "Unknown").strip()
        if loc and loc != "Unknown":
            # Simplify location string if needed
            location_counter[loc] += 1

    top_companies = [{"name": name, "count": count} for name, count in company_counter.most_common(5)]
    top_locations = [{"name": name, "count": count} for name, count in location_counter.most_common(5)]

    return jsonify({
        "success": True,
        "filename": loaded_filename,
        "total_jobs": len(jobs),
        "platform_breakdown": dict(platform_counter),
        "top_companies": top_companies,
        "top_locations": top_locations,
        "available_platforms": list(PLATFORM_MAP.keys())
    })


# In-memory status for manual trigger crawls
crawl_status_lock = threading.Lock()
crawl_state = {
    "is_running": False,
    "started_at": None,
    "completed_at": None,
    "status": "idle",  # idle, running, success, error
    "message": "Ready",
    "keywords": "",
    "platforms": [],
    "jobs_crawled": 0,
    "current_platform": "",
    "completed_platforms_count": 0,
    "total_platforms_count": 0,
    "platform_statuses": {},
    "logs": []
}


def async_crawl_task(platforms, keywords, location, pages, details, time_filter="24h"):
    global crawl_state
    with crawl_status_lock:
        crawl_state["is_running"] = True
        crawl_state["status"] = "running"
        crawl_state["started_at"] = datetime.now().strftime("%H:%M:%S")
        crawl_state["keywords"] = keywords
        crawl_state["platforms"] = platforms
        crawl_state["jobs_crawled"] = 0
        crawl_state["current_platform"] = ""
        crawl_state["completed_platforms_count"] = 0
        crawl_state["total_platforms_count"] = len(platforms)
        crawl_state["platform_statuses"] = {p: {"status": "pending", "jobs": 0, "message": "Menunggu giliran..."} for p in platforms}
        crawl_state["message"] = f"Memulai crawling {len(platforms)} platform untuk '{keywords}' (Filter Waktu: {time_filter})..."
        crawl_state["logs"] = [f"[{crawl_state['started_at']}] Memulai crawling {len(platforms)} platform untuk '{keywords}' (Filter Waktu: {time_filter}, Lokasi: {location})."]

    def progress_callback(platform_name, status, count, msg):
        global crawl_state
        with crawl_status_lock:
            ts = datetime.now().strftime("%H:%M:%S")
            p_name = platform_name.lower()

            if status == "start":
                icon = "[PROSES]"
                crawl_state["current_platform"] = p_name
                crawl_state["platform_statuses"][p_name] = {
                    "status": "running",
                    "jobs": 0,
                    "message": f"Proses crawling {platform_name.upper()} sedang berlangsung...",
                    "timestamp": ts
                }
                crawl_state["message"] = f"Sedang mencrawl platform [{platform_name.upper()}]..."
            elif status == "success":
                icon = "[OK]"
                crawl_state["completed_platforms_count"] += 1
                crawl_state["jobs_crawled"] += count
                crawl_state["platform_statuses"][p_name] = {
                    "status": "success",
                    "jobs": count,
                    "message": f"Selesai: {count} lowongan ditemukan",
                    "timestamp": ts
                }
                crawl_state["message"] = f"[{platform_name.upper()}] Selesai ({count} lowongan). Total sejauh ini: {crawl_state['jobs_crawled']}."
            elif status == "empty":
                icon = "[KOSONG]"
                crawl_state["completed_platforms_count"] += 1
                crawl_state["platform_statuses"][p_name] = {
                    "status": "empty",
                    "jobs": 0,
                    "message": "Selesai: tidak ada lowongan yang cocok",
                    "timestamp": ts
                }
                crawl_state["message"] = f"[{platform_name.upper()}] Selesai, tidak ada lowongan yang cocok."
            elif status == "error":
                icon = "[ERROR]"
                crawl_state["completed_platforms_count"] += 1
                crawl_state["platform_statuses"][p_name] = {
                    "status": "error",
                    "jobs": 0,
                    "message": f"Error: {msg}",
                    "timestamp": ts
                }
                crawl_state["message"] = f"[{platform_name.upper()}] Terjadi kesalahan."

            crawl_state["logs"].append(f"[{ts}] {icon} {msg}")

    try:
        jobs = run_multi_crawler(
            platforms=platforms,
            keywords=keywords,
            location=location,
            pages=pages,
            details=details,
            time_filter=time_filter,
            headful=False,
            progress_callback=progress_callback
        )

        with crawl_status_lock:
            crawl_state["is_running"] = False
            crawl_state["status"] = "success"
            crawl_state["completed_at"] = datetime.now().strftime("%H:%M:%S")
            crawl_state["jobs_crawled"] = len(jobs)
            crawl_state["message"] = f"Berhasil mengumpulkan {len(jobs)} lowongan pekerjaan dari {len(platforms)} platform!"
            crawl_state["logs"].append(f"[{crawl_state['completed_at']}] Seluruh proses crawling selesai. Total lowongan terkumpul: {len(jobs)}.")
    except Exception as err:
        with crawl_status_lock:
            crawl_state["is_running"] = False
            crawl_state["status"] = "error"
            crawl_state["message"] = f"Crawling gagal: {str(err)}"
            crawl_state["logs"].append(f"[{datetime.now().strftime('%H:%M:%S')}] Crawling gagal: {str(err)}")



@app.route("/api/trigger-crawl", methods=["POST"])
def api_trigger_crawl():
    global crawl_state
    with crawl_status_lock:
        if crawl_state["is_running"]:
            return jsonify({
                "success": False,
                "message": "Crawler sedang berjalan di background. Mohon tunggu hingga selesai."
            }), 400

    data = request.json or {}
    keywords = data.get("keywords", config.DEFAULT_KEYWORDS)
    location = data.get("location", config.DEFAULT_LOCATION)
    pages = int(data.get("pages", 2))
    details = bool(data.get("details", True))
    time_filter = data.get("time_filter", "24h")
    selected_platforms = data.get("platforms", list(PLATFORM_MAP.keys()))

    if not selected_platforms:
        selected_platforms = list(PLATFORM_MAP.keys())

    # Start background thread
    t = threading.Thread(
        target=async_crawl_task,
        args=(selected_platforms, keywords, location, pages, details, time_filter),
        daemon=True
    )
    t.start()

    return jsonify({
        "success": True,
        "message": f"Crawling dimulai di background (Filter Waktu: {time_filter}) untuk platform: {', '.join(selected_platforms)}"
    })


@app.route("/api/crawl-status", methods=["GET"])
def api_crawl_status():
    with crawl_status_lock:
        return jsonify({
            "success": True,
            "state": crawl_state
        })


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5000))
    logger.info(f"Starting Web Application Server on http://{host}:{port}")
    app.run(host=host, port=port, debug=True)
