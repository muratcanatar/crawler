"""
Thread-safe in-memory index with optional SQLite persistence.
"""
import threading
import sqlite3
import os
from typing import Dict, List, Optional, Set
from .models import PageResult


class ThreadSafeIndex:
    """
    Stores crawled pages in memory, protected by an RLock.
    Optionally persists to SQLite so crawls can be resumed.
    """

    def __init__(self, persist_path: Optional[str] = None):
        self._index: Dict[str, PageResult] = {}
        self._lock = threading.RLock()
        self._persist_path = persist_path

        if persist_path and os.path.exists(persist_path):
            self._load_from_db()

    # ------------------------------------------------------------------ write

    def add(self, page: PageResult) -> bool:
        """Add a page. Returns False if already present."""
        with self._lock:
            if page.url in self._index:
                return False
            self._index[page.url] = page
            if self._persist_path:
                self._save_page(page)
            return True

    # ------------------------------------------------------------------- read

    def contains(self, url: str) -> bool:
        with self._lock:
            return url in self._index

    def get_all(self) -> List[PageResult]:
        with self._lock:
            return list(self._index.values())

    def size(self) -> int:
        with self._lock:
            return len(self._index)

    def get_visited_urls(self) -> Set[str]:
        with self._lock:
            return set(self._index.keys())

    # ------------------------------------------------------ sqlite persistence

    def _save_page(self, page: PageResult) -> None:
        conn = sqlite3.connect(self._persist_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pages (
                    url        TEXT PRIMARY KEY,
                    origin_url TEXT,
                    depth      INTEGER,
                    title      TEXT,
                    content    TEXT,
                    crawled_at REAL
                )
            """)
            conn.execute(
                "INSERT OR REPLACE INTO pages VALUES (?,?,?,?,?,?)",
                (page.url, page.origin_url, page.depth,
                 page.title, page.content, page.crawled_at),
            )
            conn.commit()
        finally:
            conn.close()

    def _load_from_db(self) -> None:
        conn = sqlite3.connect(self._persist_path)
        try:
            rows = conn.execute(
                "SELECT url, origin_url, depth, title, content, crawled_at FROM pages"
            ).fetchall()
            for row in rows:
                page = PageResult(
                    url=row[0], origin_url=row[1], depth=row[2],
                    title=row[3], content=row[4], crawled_at=row[5],
                )
                self._index[page.url] = page
        except Exception:
            pass
        finally:
            conn.close()
