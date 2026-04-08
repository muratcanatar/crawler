"""
JobManager — tracks multiple concurrent crawler jobs.

Active crawlers are held in memory for live stats / long polling.
Completed/interrupted jobs are read from data/{crawlerId}.data on disk.
"""
import threading
import time
from typing import Dict, List, Optional, Tuple

from .file_storage import FileStorage
from .indexer import WebCrawler
from .models import CrawlStats


class JobManager:
    """Create, track, and query crawler jobs."""

    def __init__(self, file_storage: FileStorage):
        self._fs = file_storage
        self._active: Dict[str, WebCrawler] = {}
        self._lock = threading.Lock()

    def create_job(self, url: str, depth: int,
                   max_rate: float = 5.0, queue_capacity: int = 500) -> str:
        """Start a new crawl job. Returns the Crawler ID."""
        crawler = WebCrawler(
            self._fs,
            max_rate=max_rate,
            max_queue_size=queue_capacity,
        )
        job_id = crawler.start(url, depth)
        with self._lock:
            self._active[job_id] = crawler

        # Background cleanup when crawler finishes
        threading.Thread(
            target=self._wait_and_cleanup, args=(job_id, crawler), daemon=True
        ).start()
        return job_id

    def stop_job(self, job_id: str) -> bool:
        with self._lock:
            crawler = self._active.get(job_id)
        if crawler:
            crawler.stop()
            return True
        return False

    def get_active_crawler(self, job_id: str) -> Optional[WebCrawler]:
        with self._lock:
            return self._active.get(job_id)

    def get_job_data(self, job_id: str) -> Optional[dict]:
        """
        Get job data: live from memory if active, otherwise from file.
        """
        with self._lock:
            crawler = self._active.get(job_id)
        if crawler:
            s = crawler.get_stats()
            return {
                "job_id": job_id,
                "origin_url": crawler._origin_url,
                "depth": crawler._max_depth,
                "status": "running" if s.is_running else "completed",
                "created_at": getattr(crawler, '_created_at', time.time()),
                "stats": {
                    "urls_processed": s.urls_processed,
                    "urls_queued": s.urls_queued,
                    "urls_failed": s.urls_failed,
                    "queue_depth": s.queue_depth,
                    "is_throttled": s.is_throttled,
                    "is_running": s.is_running,
                },
                "total_logs": crawler.get_total_log_count(),
            }
        return self._fs.read_job_file(job_id)

    def list_jobs(self) -> List[dict]:
        """List all jobs (active + completed), newest first."""
        # Merge active crawlers with disk files
        file_jobs = self._fs.list_job_files()
        active_ids = set()
        with self._lock:
            active_ids = set(self._active.keys())

        # Update file jobs with live stats for active ones
        result = []
        seen = set()
        for job in file_jobs:
            jid = job["job_id"]
            seen.add(jid)
            if jid in active_ids:
                live = self.get_job_data(jid)
                if live:
                    result.append(live)
                    continue
            result.append(job)

        # Add any active jobs not yet in files
        for jid in active_ids:
            if jid not in seen:
                live = self.get_job_data(jid)
                if live:
                    result.append(live)

        result.sort(key=lambda j: j.get("created_at", 0), reverse=True)
        return result

    def list_active_job_ids(self) -> List[str]:
        with self._lock:
            return list(self._active.keys())

    def stop_all_active(self) -> int:
        ids = self.list_active_job_ids()
        stopped = 0
        for jid in ids:
            if self.stop_job(jid):
                stopped += 1
        return stopped

    def _wait_and_cleanup(self, job_id: str, crawler: WebCrawler) -> None:
        """Wait for crawler to finish, then remove from active."""
        while True:
            s = crawler.get_stats()
            if not s.is_running:
                break
            time.sleep(1.0)
        # Small delay to ensure final flush
        time.sleep(0.5)
        with self._lock:
            self._active.pop(job_id, None)
