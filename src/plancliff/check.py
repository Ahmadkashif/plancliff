"""The whole job: slice, run, fit."""
from __future__ import annotations

import tempfile
from pathlib import Path

from .forecast import Forecast, forecast
from .measure import Point, plan, run
from .queries import refuse
from .slices import make_slice, open_read_only, quote, tables


def sizes(rows: int, count: int = 8, biggest: int = 128_000) -> list[int]:
    """Doubling sizes that end at the table or at `biggest`."""
    top = min(rows, biggest)
    return sorted({max(1, top >> i) for i in range(count) if top >> i >= 250} or {top})


def measure(source: Path, table: str, queries: list[tuple[str, str]], steps: list[int], order: str | None = None, stop_after: float = 1.5,
            say=lambda text: None) -> dict[str, tuple[list[Point], list]]:
    seen: dict[str, tuple[list[Point], list]] = {name: ([], []) for name, _ in queries}
    with tempfile.TemporaryDirectory(prefix="plancliff-") as folder:
        for n in steps:
            path = Path(folder) / f"{n}.db"
            got = make_slice(source, path, table, n, order)
            say(f"{got:,} rows")
            for name, sql in queries:
                points, plans = seen[name]
                if points and not points[-1].finished:
                    continue  # it will only get slower
                p = plan(path, sql)
                if not plans or plans[-1][1] != p:
                    plans.append((got, p))
                points.append(run(path, sql, got, stop_after))
        # Other programs slow a run down but never speed it up, so time the lighter ones again later and keep the best.
        for name, sql in queries:
            for n, p in zip(steps, seen[name][0]):
                if p.finished and p.ms < 300:
                    p.ms = min(p.ms, run(Path(folder) / f"{n}.db", sql, p.rows, stop_after, count=False).ms)
    return seen


def check(source: Path, table: str, queries: list[tuple[str, str]], limit: float, target: int | None = None, order: str | None = None,
          biggest: int = 128_000, stop_after: float = 1.5, say=lambda text: None) -> tuple[list[Forecast], list[tuple[str, str]], int]:
    """Returns forecasts, refused queries with the reason, and the size of the table now."""
    db = open_read_only(source)
    try:
        if table not in tables(db):
            raise ValueError(f"no table named {table}")
        rows = db.execute(f"SELECT count(*) FROM {quote(table)}").fetchone()[0]
        if order and order not in [c[1] for c in db.execute(f"PRAGMA table_xinfo({quote(table)})")]:
            raise ValueError(f"no column named {order}")
        why = {name: refuse(db, sql) for name, sql in queries}
    finally:
        db.close()
    if rows < 1000:
        raise ValueError(f"{table} has {rows} rows; at least 1,000 are needed to see growth")
    good = [(n, q) for n, q in queries if not why[n]]
    target = target or rows * 10
    seen = measure(source, table, good, sizes(rows, biggest=biggest), order, stop_after, say)
    return [forecast(n, q, *seen[n], limit, target) for n, q in good], [(n, w) for n, w in why.items() if w], rows
