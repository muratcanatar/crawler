"""
WebCrawler — BFS-based concurrent web crawler with flat-file storage.

Each crawl creates a unique Crawler ID in the format [EpochTimeCreated_ThreadID].
State is persisted to data/{crawlerId}.data (JSON).
Visited URLs go to data/visited_urls.data.
Word frequencies go to storage/{letter}.data.
"""
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from typing import List, Optional, Set

from .models import CrawlStats, CrawlerJob, PageResult
from .parser import PageParser
from .rate_limiter import TokenBucketRateLimiter
from .file_storage import FileStorage

# ------------------------------------------------------------------ constants
_DEFAULT_WORKERS   = 5
_DEFAULT_QUEUE_CAP = 500
_DEFAULT_RATE      = 5.0
_REQUEST_TIMEOUT   = 10
_MAX_RESPONSE_BYTES = 1_000_000


def _extract_words(text: str) -> Counter:
    """Extract words and their frequencies from text."""
    words = re.findall(r'[a-zA-Z\u00c0-\u024f]+', text.lower())
    return Counter(w for w in words if len(w) > 1)


class WebCrawler:
    """
    A single crawl job. Each instance produces one Crawler ID,
    manages its own thread pool, and writes to the shared FileStorage.
    """

    def __init__(
        self,
        file_storage: FileStorage,
        max_rate: float = _DEFAULT_RATE,
        max_workers: int = _DEFAULT_WORKERS,
        max_queue_size: int = _DEFAULT_QUEUE_CAP,
    ):
        self._fs = file_storage
        self._rate_limiter = TokenBucketRateLimiter(rate=max_rate, capacity=max_workers)
        self._max_workers = max_workers
        self._max_queue_size = max_queue_size

        self._work_queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self._visited: Set[str] = set()
        self._visited_lock = threading.Lock()

        self._stats = CrawlStats()
        self._stats_lock = threading.Lock()

        self._logs: List[str] = []
        self._logs_lock = threading.Lock()

        self._workers: list = []
        self._stop_event = threading.Event()

        self._job_id: Optional[str] = None
        self._job_id_ready = threading.Event()
        self._origin_url = ""
        self._max_depth = 0

    # ------------------------------------------------------------------ public

    def start(self, origin: str, k: int) -> str:
        """
        Begin a crawl from *origin* to max depth *k*.
        Spawns a coordinator thread whose ID forms the Crawler ID.
        Returns the Crawler ID once it's generated.
        """
        self._origin_url = origin
        self._max_depth = k
        self._stop_event.clear()
        self._job_id_ready.clear()

        coord = threading.Thread(target=self._coordinator, args=(origin, k), daemon=True)
        coord.start()

        # Wait for coordinator to generate the job ID
        self._job_id_ready.wait(timeout=5.0)
        return self._job_id

    def stop(self) -> None:
        """Signal workers to stop and mark job as interrupted."""
        self._stop_event.set()
        # Drain pending work so coordinator's queue.join() can complete.
        while True:
            try:
                self._work_queue.get_nowait()
                self._work_queue.task_done()
            except queue.Empty:
                break
        with self._stats_lock:
            self._stats.is_running = False
        if self._job_id:
            self._add_log("Crawl interrupted by user")
            self._flush_to_file(status="interrupted")

    def get_stats(self) -> CrawlStats:
        with self._stats_lock:
            s = self._stats
            return CrawlStats(
                urls_processed=s.urls_processed,
                urls_queued=s.urls_queued,
                urls_failed=s.urls_failed,
                queue_depth=self._work_queue.qsize(),
                is_throttled=self._rate_limiter.is_throttled,
                is_running=s.is_running,
            )

    def get_logs(self, since: int = 0) -> List[str]:
        """Return log lines starting from index `since`."""
        with self._logs_lock:
            return list(self._logs[since:])

    def get_total_log_count(self) -> int:
        with self._logs_lock:
            return len(self._logs)

    @property
    def job_id(self) -> Optional[str]:
        return self._job_id

    # --------------------------------------------------------------- internals

    def _add_log(self, message: str) -> None:
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {message}"
        with self._logs_lock:
            self._logs.append(line)

    def _flush_to_file(self, status: str = "running") -> None:
        """Write current state to the [crawlerId].data file."""
        if not self._job_id:
            return
        with self._stats_lock:
            stats = {
                "urls_processed": self._stats.urls_processed,
                "urls_queued": self._stats.urls_queued,
                "urls_failed": self._stats.urls_failed,
                "queue_depth": self._work_queue.qsize(),
            }
        with self._logs_lock:
            logs = list(self._logs)

        # Snapshot current queue (best-effort, non-blocking)
        queue_urls = []
        try:
            for item in list(self._work_queue.queue):
                queue_urls.append(item[0])
        except Exception:
            pass

        data = {
            "job_id": self._job_id,
            "origin_url": self._origin_url,
            "depth": self._max_depth,
            "status": status,
            "created_at": getattr(self, '_created_at', time.time()),
            "max_rate": self._rate_limiter._rate,
            "queue_capacity": self._max_queue_size,
            "stats": stats,
            "logs": logs,
            "queue": queue_urls,
        }
        self._fs.save_job_file(self._job_id, data)

    def _coordinator(self, origin: str, k: int) -> None:
        """Coordinator thread: generates Crawler ID and manages lifecycle."""
        # Generate crawler ID: EpochTimeCreated_ThreadID
        self._created_at = time.time()
        epoch = int(self._created_at)
        thread_id = threading.get_ident()
        self._job_id = f"{epoch}_{thread_id}"

        # Create job data file immediately
        self._fs.create_job_file(
            self._job_id, origin, k,
            max_rate=self._rate_limiter._rate,
            queue_capacity=self._max_queue_size,
        )
        self._add_log(f"Crawler started. Origin: {origin}, Depth: {k}")
        self._add_log(f"Crawler ID: {self._job_id}")

        # Signal that job_id is ready
        self._job_id_ready.set()

        # Read visited URLs from file
        self._visited = self._fs.read_visited_urls()
        self._add_log(f"Loaded {len(self._visited)} previously visited URLs")

        # Check if origin already visited
        if origin in self._visited:
            self._add_log(f"Origin URL already visited: {origin}")
            self._flush_to_file(status="completed")
            return

        # Seed queue with origin
        with self._visited_lock:
            self._visited.add(origin)
        self._fs.add_visited_url(origin)
        self._work_queue.put((origin, origin, 0, k))
        with self._stats_lock:
            self._stats.urls_queued += 1
            self._stats.is_running = True

        # Start worker threads
        self._workers = []
        for _ in range(self._max_workers):
            t = threading.Thread(target=self._worker_loop, daemon=True)
            t.start()
            self._workers.append(t)
        self._add_log(f"Started {self._max_workers} worker threads")

        # Wait for all work to finish
        self._work_queue.join()
        self._stop_event.set()
        for w in self._workers:
            w.join(timeout=2.0)

        with self._stats_lock:
            self._stats.is_running = False

        if self._stop_event.is_set():
            self._add_log(
                f"Crawl interrupted. Processed: {self._stats.urls_processed}, "
                f"Failed: {self._stats.urls_failed}"
            )
            self._flush_to_file(status="interrupted")
        else:
            self._add_log(
                f"Crawl completed. Processed: {self._stats.urls_processed}, "
                f"Failed: {self._stats.urls_failed}"
            )
            self._flush_to_file(status="completed")

    def _try_mark_visited(self, url: str) -> bool:
        with self._visited_lock:
            if url in self._visited:
                return False
            self._visited.add(url)
            return True

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                item = self._work_queue.get(timeout=2.0)
            except queue.Empty:
                continue
            try:
                self._process(item)
            except Exception as e:
                with self._stats_lock:
                    self._stats.urls_failed += 1
                self._add_log(f"Error: {e}")
            finally:
                self._work_queue.task_done()

    def _process(self, item) -> None:
        url, origin, depth, max_depth = item

        # Rate limiting
        if not self._rate_limiter.acquire(timeout=30.0):
            with self._stats_lock:
                self._stats.urls_failed += 1
            self._add_log(f"Rate limit timeout: {url}")
            return

        # Fetch
        html = self._fetch(url)
        if html is None:
            with self._stats_lock:
                self._stats.urls_failed += 1
            return

        # Parse
        parser = PageParser(url)
        try:
            parser.feed(html)
        except Exception:
            pass

        # Extract words and store in letter files
        word_freq = _extract_words(parser.text)
        if word_freq:
            self._fs.store_words(dict(word_freq), url, origin, depth)

        # Mark visited in file
        self._fs.add_visited_url(url)

        with self._stats_lock:
            self._stats.urls_processed += 1

        self._add_log(
            f"Indexed: {url} (depth={depth}, words={len(word_freq)}, "
            f"links={len(parser.links)})"
        )

        # Periodic flush to data file (every 10 pages)
        if self._stats.urls_processed % 10 == 0:
            self._flush_to_file()

        # Enqueue children
        if depth < max_depth:
            for link in set(parser.links):
                if self._try_mark_visited(link):
                    try:
                        self._work_queue.put_nowait(
                            (link, origin, depth + 1, max_depth)
                        )
                        with self._stats_lock:
                            self._stats.urls_queued += 1
                    except queue.Full:
                        with self._visited_lock:
                            self._visited.discard(link)

    def _fetch(self, url: str) -> Optional[str]:
        req = urllib.request.Request(
            url, headers={"User-Agent": "BrightwaveCrawler/1.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    self._add_log(f"HTTP {resp.status}: {url}")
                    return None
                content_type = resp.headers.get("Content-Type", "")
                if "text/html" not in content_type:
                    return None
                raw = resp.read(_MAX_RESPONSE_BYTES)
                charset = "utf-8"
                if "charset=" in content_type:
                    charset = content_type.split("charset=")[-1].strip().split(";")[0]
                return raw.decode(charset, errors="replace")
        except Exception as e:
            self._add_log(f"Fetch error ({url}): {e}")
            return None
