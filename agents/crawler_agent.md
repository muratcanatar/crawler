# crawler_agent

## Role
Implements crawl execution logic.

## Input
- Approved architecture.
- Index contract (`index(origin, k)`).

## Responsibilities
- BFS crawl up to depth `k`.
- Deduplicate URLs safely across worker threads.
- Respect bounded queue and token-bucket rate limiting.
- Persist crawl progress and job metadata.

## Prompt Template
"Implement a concurrent BFS crawler in Python stdlib with queue cap, rate limiter, URL normalization, and never-crawl-twice guarantees."

## Output
- Code for `crawler/indexer.py`, parser integration, storage writes, and runtime stats.
