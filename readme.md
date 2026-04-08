# Web Crawler + Search (Multi-Agent Build)

This project implements the same core system as Project 1 (`index` + `search`) but is delivered with an explicit multi-agent AI workflow and documentation.

## What It Does
- `index(origin, k)`: crawls from `origin` up to depth `k` (BFS style), never crawling the same URL twice.
- `search(query)`: returns relevant URLs as triples `(relevant_url, origin_url, depth)`.
- Search can run while indexing is active and will reflect newly discovered pages.
- Includes back pressure via bounded queue + token-bucket request rate limiting.

## Run Locally
```bash
python main.py
```

### CLI commands (one-shot)
```bash
python main.py index https://example.com 2
python main.py index https://example.com 2 --no-wait
python main.py search "python crawler"
python main.py status
python main.py stop <job_id>
```

### Web UI (optional)
```bash
python app.py
```
Open `http://localhost:3600`.

## Interactive CLI Commands
- `index <url> [depth]`: start crawl and wait with live status.
- `indexbg <url> [depth]`: start crawl in background.
- `search <query...>`: query while crawl may still be active.
- `status [job_id]`: inspect queue depth, failures, processed count, throttle state.
- `stop <job_id>`: stop a running crawl.
- `clear`: clear persisted data.

## Architecture
- `crawler/indexer.py`: concurrent workers, BFS queue, deduplication, back pressure.
- `crawler/parser.py`: stdlib `HTMLParser` link/text extraction.
- `crawler/file_storage.py`: persistent flat-file storage for visited URLs, jobs, and word index files.
- `crawler/searcher.py`: term search, scoring, pagination.
- `crawler/job_manager.py`: handles active jobs and lifecycle.
- `main.py`: CLI orchestration.
- `app.py` + `static/`: browser-accessible API/UI.

## Data and Persistence
- Job metadata: `data/<job_id>.data`
- Visited URLs: `data/visited_urls.data`
- Search index shards: `data/storage/<letter>.data`

This allows continuation between runs and supports searching while indexing continues.

## Required Deliverables Included
- `product_prd.md`
- `readme.md`
- `recommendation.md`
- `multi_agent_workflow.md`
- agent definition files under `agents/`
