"""
Flat-file storage for the Brightwave crawler.

Directory structure:
    data/
        visited_urls.data           — one URL per line (global)
        {crawlerId}.data            — per-job JSON (status, stats, logs, queue)
    storage/
        {letter}.data               — word index, JSON Lines format
"""
import json
import os
import threading
import time
from typing import Dict, List, Optional, Set


class FileStorage:
    """Thread-safe flat-file storage manager."""

    def __init__(self, base_dir: str):
        self.data_dir = os.path.join(base_dir, "data")
        self.storage_dir = os.path.join(base_dir, "data", "storage")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.storage_dir, exist_ok=True)

        self._visited_lock = threading.Lock()
        self._letter_locks: Dict[str, threading.Lock] = {}
        self._letter_meta_lock = threading.Lock()
        self._job_file_lock = threading.Lock()

    # ────────────────────── visited_urls.data ──────────────────────

    def read_visited_urls(self) -> Set[str]:
        """Read all visited URLs. Creates empty file if missing."""
        path = os.path.join(self.data_dir, "visited_urls.data")
        with self._visited_lock:
            if not os.path.exists(path):
                open(path, "w").close()
                return set()
            with open(path, "r") as f:
                return {line.strip() for line in f if line.strip()}

    def add_visited_url(self, url: str) -> None:
        """Append a single URL to visited_urls.data."""
        path = os.path.join(self.data_dir, "visited_urls.data")
        with self._visited_lock:
            with open(path, "a") as f:
                f.write(url + "\n")

    # ────────────────────── {crawlerId}.data ──────────────────────

    def create_job_file(self, job_id: str, origin_url: str, depth: int,
                        max_rate: float, queue_capacity: int) -> None:
        """Create initial per-job JSON file."""
        path = os.path.join(self.data_dir, f"{job_id}.data")
        data = {
            "job_id": job_id,
            "origin_url": origin_url,
            "depth": depth,
            "status": "running",
            "created_at": time.time(),
            "max_rate": max_rate,
            "queue_capacity": queue_capacity,
            "stats": {
                "urls_processed": 0, "urls_queued": 0,
                "urls_failed": 0, "queue_depth": 0,
            },
            "logs": [],
            "queue": [],
        }
        with self._job_file_lock:
            with open(path, "w") as f:
                json.dump(data, f, indent=2)

    def save_job_file(self, job_id: str, data: dict) -> None:
        """Overwrite a job file with updated data."""
        path = os.path.join(self.data_dir, f"{job_id}.data")
        with self._job_file_lock:
            with open(path, "w") as f:
                json.dump(data, f, indent=2)

    def read_job_file(self, job_id: str) -> Optional[dict]:
        """Read a job's data file. Returns None if not found."""
        path = os.path.join(self.data_dir, f"{job_id}.data")
        if not os.path.exists(path):
            return None
        with self._job_file_lock:
            with open(path, "r") as f:
                return json.load(f)

    def list_job_files(self) -> List[dict]:
        """List all jobs, newest first."""
        jobs = []
        if not os.path.exists(self.data_dir):
            return jobs
        for fname in os.listdir(self.data_dir):
            if fname.endswith(".data") and fname != "visited_urls.data":
                job_id = fname[:-5]
                try:
                    data = self.read_job_file(job_id)
                    if data:
                        jobs.append(data)
                except Exception:
                    pass
        jobs.sort(key=lambda j: j.get("created_at", 0), reverse=True)
        return jobs

    # ────────────────────── storage/{letter}.data ──────────────────────

    def _letter_lock(self, letter: str) -> threading.Lock:
        with self._letter_meta_lock:
            if letter not in self._letter_locks:
                self._letter_locks[letter] = threading.Lock()
            return self._letter_locks[letter]

    def store_words(self, word_freq: Dict[str, int], url: str,
                    origin_url: str, depth: int) -> None:
        """Store word frequencies into storage/{letter}.data files (JSON Lines)."""
        by_letter: Dict[str, List[dict]] = {}
        for word, freq in word_freq.items():
            if not word:
                continue
            ch = word[0].lower()
            key = ch if ch.isalpha() else "_"
            by_letter.setdefault(key, []).append({
                "word": word, "url": url,
                "origin": origin_url, "depth": depth, "freq": freq,
            })
        for letter, entries in by_letter.items():
            path = os.path.join(self.storage_dir, f"{letter}.data")
            lock = self._letter_lock(letter)
            with lock:
                with open(path, "a") as f:
                    for e in entries:
                        f.write(json.dumps(e) + "\n")

    def search_words(self, terms: List[str], origin_url: Optional[str] = None) -> List[dict]:
        """Search for terms in storage/{letter}.data. Returns entries sorted by freq."""
        by_letter: Dict[str, List[str]] = {}
        for t in terms:
            if not t:
                continue
            ch = t[0].lower()
            key = ch if ch.isalpha() else "_"
            by_letter.setdefault(key, []).append(t.lower())

        results: List[dict] = []
        for letter, letter_terms in by_letter.items():
            path = os.path.join(self.storage_dir, f"{letter}.data")
            if not os.path.exists(path):
                continue
            lock = self._letter_lock(letter)
            with lock:
                with open(path, "r") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            entry = json.loads(line)
                            if entry.get("word", "").lower() in letter_terms:
                                if origin_url and entry.get("origin") != origin_url:
                                    continue
                                results.append(entry)
                        except json.JSONDecodeError:
                            continue
        results.sort(key=lambda x: x.get("freq", 0), reverse=True)
        return results

    def clear_all(self) -> None:
        """Remove all data and storage files."""
        import shutil
        for d in (self.data_dir, self.storage_dir):
            if os.path.exists(d):
                shutil.rmtree(d)
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.storage_dir, exist_ok=True)
