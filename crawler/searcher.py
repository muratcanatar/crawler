"""
SearchEngine — filesystem-based search using data/storage/{letter}.data files.

Scoring formula:
  score = (frequency × 10) + 1000 (exact match bonus) − (depth × 5)

Results can be sorted by relevance (score) or frequency.
"""
import re
from typing import Dict, List, Tuple

from .file_storage import FileStorage


class SearchEngine:
    def __init__(self, file_storage: FileStorage):
        self._fs = file_storage

    def search(self, query: str, limit: int = 20, page: int = 1,
               sort_by: str = "relevance", origin_url: str = "") -> Tuple[List[dict], int]:
        """
        Search for query terms in the filesystem letter files.
        Returns (paginated_results, total_count).
        Each result: {"url", "origin", "depth", "freq", "relevance_score"}.
        """
        terms = [t.lower() for t in re.split(r"\s+", query.strip()) if t]
        if not terms:
            return [], 0

        # Get all matching entries from letter files
        raw = self._fs.search_words(terms, origin_url=origin_url.strip() or None)

        # Deduplicate by URL — aggregate frequencies, pick min depth
        by_url: Dict[str, dict] = {}
        for entry in raw:
            url = entry["url"]
            freq = entry.get("freq", 1)
            depth = entry.get("depth", 0)

            if url not in by_url:
                by_url[url] = {
                    "url": url,
                    "origin": entry.get("origin", ""),
                    "depth": depth,
                    "freq": 0,
                }
            by_url[url]["freq"] += freq
            # Keep minimum depth (closest to origin)
            if depth < by_url[url]["depth"]:
                by_url[url]["depth"] = depth

        # Calculate relevance score for each URL
        # score = (frequency × 10) + 1000 (exact match bonus) − (depth × 5)
        for data in by_url.values():
            data["relevance_score"] = (data["freq"] * 10) + 1000 - (data["depth"] * 5)

        # Sort
        if sort_by == "frequency":
            results = sorted(by_url.values(), key=lambda x: x["freq"], reverse=True)
        else:  # relevance (default)
            results = sorted(by_url.values(), key=lambda x: x["relevance_score"], reverse=True)

        total = len(results)

        # Paginate
        start = (page - 1) * limit
        end = start + limit
        return results[start:end], total
