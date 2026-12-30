"""Run one query on one slice and record what it cost."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .slices import open_read_only

TICK = 200  # count work in lots of this many SQLite instructions


@dataclass
class Point:
    rows: int
    ms: float
    work: int          # SQLite instructions, the same on every machine
    finished: bool = True


def drain(cursor: sqlite3.Cursor) -> None:
    while cursor.fetchmany(1000):
        pass


def run(path: Path, sql: str, rows: int, stop_after: float = 5.0, repeats: int = 5, count: bool = True) -> Point:
    """Best time of a few warm runs. A run longer than `stop_after` seconds is stopped."""
    db = open_read_only(path)
    try:
        ticks = 0
        start = time.perf_counter()

        def watch() -> int:
            nonlocal ticks
            ticks += 1
            return time.perf_counter() - start > stop_after

        work = 0
        try:
            db.set_progress_handler(watch, TICK if count else 20_000)
            drain(db.execute(sql))  # the first run also warms the cache
            first, work = time.perf_counter() - start, ticks * TICK if count else 0
            db.set_progress_handler(watch, 50_000)
            took = []
            budget = time.perf_counter() + 0.5 * min(stop_after, 10)
            while len(took) < repeats and (not took or time.perf_counter() < budget):
                start = time.perf_counter()
                drain(db.execute(sql))
                took.append(time.perf_counter() - start)
        except sqlite3.OperationalError as e:
            if "interrupted" not in str(e):
                raise
            return Point(rows, stop_after * 1000, ticks * TICK, False)
        return Point(rows, min(took or [first]) * 1000, work)
    finally:
        db.close()


def plan(path: Path, sql: str) -> list[str]:
    db = open_read_only(path)
    try:
        return [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + sql)]
    finally:
        db.close()
