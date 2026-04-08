# Product Requirements Document (PRD)

## Product
Localhost web crawler + search system, built with a multi-agent AI development workflow.

## Problem Statement
Build a crawler/search system similar to Project 1, but this time by explicitly designing and managing multiple AI agents that collaborate during development. The runtime itself can remain a regular Python app; the multi-agent requirement applies to how the system is designed and built.

## Goals
- Implement `index(origin, k)` that crawls up to depth `k`, never crawling the same URL twice.
- Implement `search(query)` that returns relevant results as triples: `(relevant_url, origin_url, depth)`.
- Allow search while indexing is active, so new results appear incrementally.
- Expose a simple CLI or UI to run crawl/search and inspect runtime state (queue depth, throttling, progress).
- Keep implementation mostly language-native (stdlib-first).

## Non-Goals
- Distributed crawl across multiple machines.
- JavaScript execution/rendering for dynamic sites.
- Full production-grade ranking stack (BM25, semantic search, etc.).

## Functional Requirements
### FR1: Indexing
- Input: `origin` URL and `k` (max hop depth).
- Use BFS-style expansion with a bounded queue.
- Deduplicate URLs with a thread-safe visited structure.
- Parse links using Python native HTML parsing utilities.
- Track per-page metadata: URL, origin URL, depth, crawl status.

### FR2: Search
- Input: query string.
- Return list of triples `(relevant_url, origin_url, depth)`.
- Relevancy can be term-frequency based with depth penalty.
- Must work while indexing continues and should reflect newly indexed pages.

### FR3: Back Pressure / Load Control
- Bounded queue depth to prevent memory blow-up.
- Global rate limiter to cap outbound fetch rate.
- Expose throttling/queue pressure status in CLI/UI.

### FR4: Operational Visibility
- Show crawl status: active/completed/interrupted.
- Show counters: processed, queued, failed, current queue depth.
- Permit listing jobs and optionally stopping active jobs.

### FR5: Optional Resume
- Persist crawl/job/index data on disk.
- Re-launch without losing historical progress.

## Technical Constraints
- Python 3 (stdlib-first).
- Avoid frameworks/libraries that solve the core exercise out-of-the-box.
- Run entirely on localhost.

## High-Level Design
- `crawler/indexer.py`: concurrent BFS crawl workers, queue, dedup, rate limiting.
- `crawler/parser.py`: HTML title/text/link extraction via stdlib parser.
- `crawler/file_storage.py`: flat-file persistence for jobs, visited URLs, and tokenized terms.
- `crawler/searcher.py`: query matching + scoring + paging.
- `crawler/job_manager.py`: job lifecycle and active job registry.
- `main.py`: CLI for `index`, `search`, `status`, `stop`, interactive mode.
- `app.py` + `static/`: optional browser UI/API for crawl and search.

## Scale and Concurrency Assumptions
- Crawl scale can be large for one machine.
- Multiple worker threads process URLs concurrently.
- Search reads from persistent data files while writes continue; per-file locks provide consistency.

## Search While Indexing Design Notes
- Current approach: shared file-backed index with lock-scoped reads/writes, so search can safely run during indexing.
- Improvement path:
  - keep an in-memory incremental posting cache for latest pages,
  - periodically compact to immutable segment files,
  - search across (hot cache + sealed segments),
  - atomically publish segment manifests for lock-light reads.
  This would reduce lock contention and improve query latency under heavy indexing.

## Acceptance Criteria
- `index` respects depth and dedup rules.
- back pressure is observable and effective.
- `search` returns triples and works during active indexing.
- CLI/UI can start crawl, query data, and inspect system health.
- repository includes required documents:
  - `product_prd.md`
  - `readme.md`
  - `recommendation.md`
  - `multi_agent_workflow.md`
  - agent description files under `agents/`
