"""Command line."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import tempfile
from pathlib import Path

from . import demo as sample
from .check import check
from .forecast import Forecast
from .page import page
from .queries import load, split

ROOT = Path(__file__).resolve().parents[2]


def span(ms: float) -> str:
    if math.isnan(ms):
        return "unknown"
    if ms < 0.1:
        return "under 0.1 ms"
    if ms < 1000:
        return f"{ms:.1f} ms" if ms < 10 else f"{ms:.0f} ms"
    s = ms / 1000
    return f"{s:.1f} s" if s < 60 else f"{s / 60:.0f} min" if s < 5400 else f"{s / 3600:.0f} hours" if s < 172_800 else f"{s / 86_400:.0f} days"


def rows_text(n: int) -> str:
    return f"{n / 1e6:.1f} million" if n >= 1e6 else f"{n // 1000:,},000" if n >= 10_000 else f"{n:,}"


def blame(plan: list[str]) -> str:
    """The plan step most likely to be behind the growth."""
    for want in ("CORRELATED", "SCAN", "TEMP B-TREE"):
        for i, line in enumerate(plan):
            if want in line:
                inner = next((l for l in plan[i + 1:] if l.startswith(("SCAN", "SEARCH"))), "") if want == "CORRELATED" else ""
                return f"{line}, {inner}" if inner else line
    return plan[0] if plan else ""


def verdict(f: Forecast, target: int) -> str:
    if f.points[-1].finished is False and f.crosses is None:
        return "too slow already"
    if f.crosses is None or f.crosses > target:
        return "ok" if f.crosses_low is None or f.crosses_low > target else "close"
    return "cliff"


def as_text(found: list[Forecast], refused, limit: float, target: int) -> str:
    out = []
    for f in found:
        v = verdict(f, target)
        out.append(f"\n{v.upper():6} {f.name}")
        cross = f"passes {limit:g} ms at about {rows_text(f.crosses)} rows" if v == "cliff" else f"stays under {limit:g} ms" if v == "ok" else f"may pass {limit:g} ms before the target"
        if v == "cliff" and f.crosses_low and f.crosses_high and f.crosses_low != f.crosses_high:
            cross += f" (between {rows_text(f.crosses_low)} and {rows_text(f.crosses_high)})"
        out.append(f"       {f.growth}; {cross}")
        out.append(f"       at {rows_text(target)} rows: {span(f.at_target)}" + (f", range {span(f.low)} to {span(f.high)}" if span(f.low) != span(f.high) else "") + ("" if f.sure else "  (unsure)"))
        out.append(f"       plan: {blame(f.plans[-1][1])}")
        out += [f"       note: {n}" for n in f.notes]
    out += [f"\nSKIPPED {name}: {why}" for name, why in refused]
    return "\n".join(out)


def as_json(found, refused, limit, target) -> str:
    def num(x):
        return None if math.isnan(x) else round(x, 3)
    return json.dumps({"limit_ms": limit, "target_rows": target, "queries": [{
        "name": f.name, "verdict": verdict(f, target), "growth": f.growth, "sure": f.sure, "crosses_rows": f.crosses, "crosses_range": [f.crosses_low, f.crosses_high],
        "ms_at_target": num(f.at_target), "ms_range": [num(f.low), num(f.high)], "plan": f.plans[-1][1], "notes": f.notes,
        "measured": [{"rows": p.rows, "ms": round(p.ms, 3), "instructions": p.work, "finished": p.finished} for p in f.points]} for f in found],
        "skipped": [{"name": n, "reason": w} for n, w in refused]}, indent=1)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="plancliff", description="Find the table size where a SQLite query becomes too slow.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="forecast the queries in a file")
    c.add_argument("database", type=Path)
    c.add_argument("--table", required=True, help="the table that will grow")
    c.add_argument("--queries", required=True, type=Path, help="SQL file; put '-- name: ...' above a query to name it")
    c.add_argument("--order", help="column that says which rows came first, such as a created date")
    c.add_argument("--limit-ms", type=float, default=200)
    c.add_argument("--target", type=int, help="table size to plan for (default: ten times today's)")
    c.add_argument("--biggest", type=int, default=128_000, help="largest slice to build")
    c.add_argument("--json", action="store_true")
    sub.add_parser("demo", help="run on a made-up table and write demo/index.html")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            with tempfile.TemporaryDirectory(prefix="plancliff-") as d:
                sample.build(Path(d) / "shop.db")
                found, refused, rows = check(Path(d) / "shop.db", "orders", split(sample.QUERIES), 200, 1_000_000)
            print(f"Made-up shop table, {rows:,} rows today, planning for 1 million, limit 200 ms\n" + as_text(found, refused, 200, 1_000_000))
            out = ROOT / "demo" / "index.html"
            out.parent.mkdir(exist_ok=True)
            out.write_text(page(json.loads((ROOT / "study/final-128000.json").read_text()), found, 200, 1_000_000), encoding="utf-8")
            print(f"\nPage: {out}")
            return 0
        if not a.database.is_file():
            raise ValueError(f"no file {a.database}")
        if a.limit_ms <= 0 or a.biggest < 1000 or (a.target is not None and a.target < 1):
            raise ValueError("--limit-ms and --target must be above 0, --biggest at least 1,000")
        queries = load(a.queries)
        if not queries:
            raise ValueError("no queries found")
        found, refused, rows = check(a.database, a.table, queries, a.limit_ms, a.target, a.order, a.biggest, say=lambda t: print(t, file=sys.stderr))
    except (ValueError, OSError, sqlite3.Error) as e:
        print(f"plancliff: {e}", file=sys.stderr)
        return 2
    target = a.target or rows * 10
    print(as_json(found, refused, a.limit_ms, target) if a.json else f"{a.table}: {rows:,} rows today, planning for {target:,}, limit {a.limit_ms:g} ms\n" + as_text(found, refused, a.limit_ms, target))
    return 1 if any(verdict(f, target) in ("cliff", "too slow already") for f in found) else 0


if __name__ == "__main__":
    sys.exit(main())
