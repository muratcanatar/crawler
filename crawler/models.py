"""
Data models for the crawler.
"""
from dataclasses import dataclass, field
import time
from typing import List


@dataclass
class PageResult:
    """Represents a single indexed web page."""
    url: str
    origin_url: str
    depth: int
    title: str = ""
    content: str = ""
    crawled_at: float = field(default_factory=time.time)


@dataclass
class CrawlStats:
    """Real-time stats about the crawler state."""
    urls_processed: int = 0
    urls_queued: int = 0
    urls_failed: int = 0
    queue_depth: int = 0
    is_throttled: bool = False
    is_running: bool = False


@dataclass
class CrawlerJob:
    """Represents a single crawler job with its metadata."""
    job_id: str              # Format: EpochTimeCreated_ThreadID
    origin_url: str
    depth: int
    status: str = "running"  # running | completed | interrupted
    created_at: float = field(default_factory=time.time)
    max_rate: float = 5.0
    queue_capacity: int = 500
    logs: List[str] = field(default_factory=list)
    stats: CrawlStats = field(default_factory=CrawlStats)

    def to_api_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "origin_url": self.origin_url,
            "depth": self.depth,
            "status": self.status,
            "created_at": self.created_at,
            "max_rate": self.max_rate,
            "queue_capacity": self.queue_capacity,
            "stats": {
                "urls_processed": self.stats.urls_processed,
                "urls_queued": self.stats.urls_queued,
                "urls_failed": self.stats.urls_failed,
                "queue_depth": self.stats.queue_depth,
                "is_throttled": self.stats.is_throttled,
                "is_running": self.stats.is_running,
            },
        }
