# Multi-Agent Workflow

## Purpose
This project was implemented with a multi-agent AI workflow, where each agent had a scoped responsibility and the human developer made final design and merge decisions.

## Agents and Responsibilities
- `architecture_agent`: defines crawler/search architecture, concurrency model, and back pressure strategy.
- `crawler_agent`: implements crawling pipeline (BFS queue, deduplication, rate-limited fetch, parsing).
- `search_agent`: implements query logic, scoring, triple-output contract, and pagination behavior.
- `docs_agent`: produces and aligns `product_prd.md`, `readme.md`, and `recommendation.md`.
- `integration_reviewer_agent`: validates consistency across modules, CLI ergonomics, and requirement coverage.

## Prompt Strategy (Condensed)
- Architecture agent prompt focused on: "stdlib-first, single-machine large scale, concurrent index+search, explicit back pressure."
- Crawler agent prompt focused on: "never crawl same URL twice, bounded queue, rate limiter, safe shared-state updates."
- Search agent prompt focused on: "query during active indexing, relevance scoring, return `(url, origin, depth)` triples."
- Docs agent prompt focused on: "evaluation-ready deliverables and clear run instructions."
- Integration reviewer prompt focused on: "find mismatches between docs, CLI, and module APIs."

## Interaction Pattern
- Stage 1: architecture proposal and acceptance criteria.
- Stage 2: parallel implementation proposals (crawler + search + docs).
- Stage 3: integration pass to resolve API mismatches and normalize output formats.
- Stage 4: final requirement check against project rubric.

## Key Decisions and Why
- **Flat-file persistence over heavy DB frameworks**: kept implementation language-native and transparent.
- **Queue cap + token bucket**: two-layer back pressure to control memory and request rate.
- **Job manager abstraction**: enables multiple crawl jobs and status monitoring.
- **Search-during-indexing support**: file-lock guarded read/write paths allow consistent incremental visibility.

## Human-in-the-Loop Governance
- Human accepted/rejected agent proposals based on requirement fit.
- Human resolved trade-offs (simplicity vs. performance vs. observability).
- Human performed final integration edits and interface normalization.

## Outputs Produced by Workflow
- Working codebase with CLI and optional web UI/API.
- `product_prd.md` for AI build guidance.
- `readme.md` for usage and architecture.
- `recommendation.md` for production direction.
- Agent definition files under `agents/`.
