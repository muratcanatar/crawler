# search_agent

## Role
Implements query behavior and result ranking.

## Input
- Indexed word/page data model.
- Search contract requiring `(relevant_url, origin_url, depth)` output.

## Responsibilities
- Parse query terms and match against index shards.
- Compute relevance score and sort/paginate results.
- Ensure search can run while indexer writes are active.

## Prompt Template
"Build a stdlib-based search module that reads incremental index files safely during concurrent writes and returns relevance-sorted URL triples."

## Output
- Code for `crawler/searcher.py` and integration expectations for CLI/API.
