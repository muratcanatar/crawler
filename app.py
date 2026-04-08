import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory
from crawler import FileStorage, JobManager, SearchEngine

app = Flask(__name__, static_folder="static")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
file_storage = FileStorage(BASE_DIR)
job_manager = JobManager(file_storage)
search_engine = SearchEngine(file_storage)

# ═══════════════════════════════════════════════════════════════════════════
#  PAGE ROUTES
# ═══════════════════════════════════════════════════════════════════════════

@app.route("/")
def page_crawler():
    return send_from_directory("static", "index.html")

@app.route("/status/<job_id>")
def page_status(job_id):
    return send_from_directory("static", "status.html")

@app.route("/search")
def page_search():
    # If query params present, treat as API call
    q = request.args.get("query", "").strip()
    if q:
        return api_search_handler()
    return send_from_directory("static", "search.html")

# ═══════════════════════════════════════════════════════════════════════════
#  CRAWLER API
# ═══════════════════════════════════════════════════════════════════════════

@app.route("/api/crawl", methods=["POST"])
def api_create_crawl():
    """Create a new crawler job. Returns crawler_id."""
    data = request.get_json(force=True)
    url = data.get("url", "").strip()
    depth = int(data.get("depth", 2))
    max_rate = float(data.get("max_rate", 5.0))
    queue_capacity = int(data.get("queue_capacity", 500))

    if not url:
        return jsonify({"error": "url is required"}), 400
    if not url.startswith("http"):
        url = "https://" + url

    job_id = job_manager.create_job(url, depth, max_rate, queue_capacity)
    return jsonify({
        "status": "started",
        "job_id": job_id,
        "url": url,
        "depth": depth,
    })


@app.route("/api/crawl/jobs")
def api_list_jobs():
    """List all crawler jobs, newest first."""
    jobs = job_manager.list_jobs()
    return jsonify({"jobs": jobs})


@app.route("/api/crawl/<job_id>/status")
def api_job_status(job_id):
    """
    Get job status with long polling support.
    Query: since_line (int) — return logs after this index.
    Long polling: waits up to 15s for new data.
    """
    since_line = int(request.args.get("since_line", 0))
    timeout = 15.0
    interval = 0.5

    start_time = time.time()

    while time.time() - start_time < timeout:
        crawler = job_manager.get_active_crawler(job_id)
        if crawler:
            logs = crawler.get_logs(since_line)
            total_logs = crawler.get_total_log_count()
            s = crawler.get_stats()

            if logs or not s.is_running:
                return jsonify({
                    "job_id": job_id,
                    "origin_url": crawler._origin_url,
                    "depth": crawler._max_depth,
                    "status": "running" if s.is_running else "completed",
                    "stats": {
                        "urls_processed": s.urls_processed,
                        "urls_queued": s.urls_queued,
                        "urls_failed": s.urls_failed,
                        "queue_depth": s.queue_depth,
                        "is_throttled": s.is_throttled,
                        "is_running": s.is_running,
                    },
                    "logs": logs,
                    "total_logs": total_logs,
                })
            time.sleep(interval)
            continue

        file_data = file_storage.read_job_file(job_id)
        if file_data is None:
            return jsonify({"error": "Job not found"}), 404

        all_logs = file_data.get("logs", [])
        return jsonify({
            "job_id": file_data["job_id"],
            "origin_url": file_data["origin_url"],
            "depth": file_data["depth"],
            "status": file_data["status"],
            "stats": file_data.get("stats", {}),
            "logs": all_logs[since_line:],
            "total_logs": len(all_logs),
        })

    crawler = job_manager.get_active_crawler(job_id)
    if crawler:
        s = crawler.get_stats()
        return jsonify({
            "job_id": job_id,
            "origin_url": crawler._origin_url,
            "depth": crawler._max_depth,
            "status": "running" if s.is_running else "completed",
            "stats": {
                "urls_processed": s.urls_processed,
                "urls_queued": s.urls_queued,
                "urls_failed": s.urls_failed,
                "queue_depth": s.queue_depth,
                "is_throttled": s.is_throttled,
                "is_running": s.is_running,
            },
            "logs": [],
            "total_logs": crawler.get_total_log_count(),
        })
    return jsonify({"logs": [], "total_logs": 0, "status": "unknown"})


@app.route("/api/crawl/<job_id>/stop", methods=["POST"])
def api_stop_job(job_id):
    """Stop a specific crawler job."""
    if job_manager.stop_job(job_id):
        return jsonify({"status": "stopped", "job_id": job_id})
    return jsonify({"error": "Job not found or already finished"}), 404

# ═══════════════════════════════════════════════════════════════════════════
#  SEARCH API — supports both /search?query= and /api/search?q=
# ═══════════════════════════════════════════════════════════════════════════

def api_search_handler():
    """Core search logic used by both /search and /api/search."""
    q = (request.args.get("query") or request.args.get("q", "")).strip()
    origin = request.args.get("origin", "").strip()
    page = int(request.args.get("page", 1))
    limit = int(request.args.get("limit", 20))
    sort_by = request.args.get("sortBy", "relevance")

    if not q:
        return jsonify({"results": [], "query": "", "total": 0, "page": 1, "total_pages": 0})

    results, total = search_engine.search(
        q, limit=limit, page=page, sort_by=sort_by, origin_url=origin
    )
    total_pages = max(1, (total + limit - 1) // limit)

    return jsonify({
        "query": q,
        "count": len(results),
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "origin": origin,
        "results": results,
    })


@app.route("/api/search")
def api_search():
    return api_search_handler()

# ═══════════════════════════════════════════════════════════════════════════
#  CLEAR
# ═══════════════════════════════════════════════════════════════════════════

@app.route("/api/clear", methods=["POST"])
def api_clear():
    """Stop all jobs and clear all data."""
    job_manager.stop_all_active()
    time.sleep(0.2)
    file_storage.clear_all()
    return jsonify({"status": "cleared"})


if __name__ == "__main__":
    os.makedirs("static", exist_ok=True)
    print("Open http://localhost:3600")
    app.run(host="0.0.0.0", port=3600, debug=False)