#!/usr/bin/env python3
"""
CLI entry point for the crawler/search system.
"""
import argparse
import os
import shlex
import sys
import time
from typing import Optional

from crawler import FileStorage, JobManager, SearchEngine


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _normalize_url(url: str) -> str:
    url = url.strip()
    if url and not url.startswith(("http://", "https://")):
        return "https://" + url
    return url


def _print_job_status_line(job: dict) -> None:
    stats = job.get("stats", {}) or {}
    state = str(job.get("status", "unknown")).upper()
    if state == "RUNNING" and stats.get("is_throttled"):
        state = "THROTTLED"
    print(
        f"[{state:^10}] id={job.get('job_id','-')} "
        f"processed={stats.get('urls_processed',0):<6} "
        f"queued={stats.get('urls_queued',0):<6} "
        f"queue_depth={stats.get('queue_depth',0):<5} "
        f"failed={stats.get('urls_failed',0):<5}"
    )


def _wait_job(manager: JobManager, job_id: str) -> None:
    while True:
        job = manager.get_job_data(job_id)
        if not job:
            print("Job not found.")
            return
        _print_job_status_line(job)
        if job.get("status") != "running":
            break
        time.sleep(0.5)


def _run_index(manager: JobManager, url: str, depth: int, max_rate: float,
               queue_capacity: int, wait: bool = True) -> None:
    url = _normalize_url(url)
    job_id = manager.create_job(url, depth, max_rate=max_rate, queue_capacity=queue_capacity)
    print(f"Started crawl job: {job_id}")
    print(f"origin={url} depth={depth} max_rate={max_rate} queue_capacity={queue_capacity}")
    if wait:
        _wait_job(manager, job_id)


def _run_search(engine: SearchEngine, query: str, limit: int, page: int,
                sort_by: str) -> None:
    results, total = engine.search(query, limit=limit, page=page, sort_by=sort_by)
    print(f"query={query!r} total={total} page={page} limit={limit} sort={sort_by}")
    if not results:
        print("(no results)")
        return
    print("triples: (relevant_url, origin_url, depth)")
    for i, item in enumerate(results, 1):
        triple = (item["url"], item.get("origin", ""), item.get("depth", 0))
        print(f"{i:>3}. {triple}")


def _run_status(manager: JobManager, job_id: Optional[str]) -> None:
    if job_id:
        job = manager.get_job_data(job_id)
        if not job:
            print("Job not found.")
            return
        _print_job_status_line(job)
        return
    jobs = manager.list_jobs()
    if not jobs:
        print("No jobs yet.")
        return
    for job in jobs:
        _print_job_status_line(job)


def _interactive(manager: JobManager, engine: SearchEngine, storage: FileStorage) -> None:
    help_text = """
Commands
--------
index <url> [depth] [--max-rate R] [--queue-capacity N]   Start crawl and wait
indexbg <url> [depth]                                      Start crawl in background
search <query ...>                                         Search while crawl runs
status [job_id]                                            Show one or all jobs
stop <job_id>                                              Stop a running job
clear                                                      Clear all persisted data
help                                                       Show this message
quit / exit                                                Exit
"""
    print(help_text)
    while True:
        try:
            line = input(">> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            return
        if not line:
            continue
        parts = shlex.split(line)
        cmd, rest = parts[0].lower(), parts[1:]
        if cmd in ("quit", "exit"):
            print("Bye.")
            return
        if cmd == "help":
            print(help_text)
            continue
        if cmd in ("index", "indexbg"):
            if not rest:
                print("Usage: index <url> [depth]")
                continue
            url = rest[0]
            depth = 2
            if len(rest) > 1 and not rest[1].startswith("--"):
                try:
                    depth = int(rest[1])
                except ValueError:
                    print("Depth must be integer.")
                    continue
            wait = cmd == "index"
            _run_index(manager, url, depth, max_rate=5.0, queue_capacity=500, wait=wait)
            continue
        if cmd == "search":
            if not rest:
                print("Usage: search <query>")
                continue
            _run_search(engine, " ".join(rest), limit=20, page=1, sort_by="relevance")
            continue
        if cmd == "status":
            _run_status(manager, rest[0] if rest else None)
            continue
        if cmd == "stop":
            if not rest:
                print("Usage: stop <job_id>")
                continue
            ok = manager.stop_job(rest[0])
            print("Stopped." if ok else "Job not found or already finished.")
            continue
        if cmd == "clear":
            for job in manager.list_jobs():
                jid = job.get("job_id")
                if jid:
                    manager.stop_job(jid)
            storage.clear_all()
            print("All data cleared.")
            continue
        print(f"Unknown command: {cmd}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Concurrent crawler + search CLI")
    sub = parser.add_subparsers(dest="cmd")

    p_index = sub.add_parser("index", help="Start an indexing job")
    p_index.add_argument("url")
    p_index.add_argument("depth", nargs="?", type=int, default=2)
    p_index.add_argument("--max-rate", type=float, default=5.0)
    p_index.add_argument("--queue-capacity", type=int, default=500)
    p_index.add_argument("--no-wait", action="store_true")

    p_search = sub.add_parser("search", help="Search indexed data")
    p_search.add_argument("query", nargs="+")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("--page", type=int, default=1)
    p_search.add_argument("--sort-by", choices=["relevance", "frequency"], default="relevance")

    p_status = sub.add_parser("status", help="Show jobs status")
    p_status.add_argument("job_id", nargs="?")

    p_stop = sub.add_parser("stop", help="Stop a running job")
    p_stop.add_argument("job_id")

    sub.add_parser("interactive", help="Interactive mode")

    args = parser.parse_args()

    storage = FileStorage(BASE_DIR)
    manager = JobManager(storage)
    engine = SearchEngine(storage)

    if args.cmd == "index":
        _run_index(
            manager,
            args.url,
            args.depth,
            max_rate=args.max_rate,
            queue_capacity=args.queue_capacity,
            wait=not args.no_wait,
        )
    elif args.cmd == "search":
        _run_search(
            engine,
            " ".join(args.query),
            limit=args.limit,
            page=args.page,
            sort_by=args.sort_by,
        )
    elif args.cmd == "status":
        _run_status(manager, args.job_id)
    elif args.cmd == "stop":
        print("Stopped." if manager.stop_job(args.job_id) else "Job not found or already finished.")
    else:
        _interactive(manager, engine, storage)


if __name__ == "__main__":
    main()
