"""Check the forecasts against real runs on much larger slices.

  study.py truth NAME ROWS   run the queries on the first ROWS calls, save the times
  study.py score NAME [BIGGEST TARGET]   forecast from slices up to BIGGEST rows, then compare at TARGET rows

Query sets: dev, first (used once for scoring, then to improve the method), final (written after that, scored once).
"""
import json
import math
import sys
import time
from pathlib import Path
from statistics import median

from plancliff.check import check
from plancliff.measure import plan, run
from plancliff.queries import load
from plancliff.slices import make_slice

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data/calls.db"
LIMIT = 200.0   # ms
CAP = 40.0      # seconds, for one run at the large sizes


def truth(part: str, rows: int) -> None:
    big = ROOT / f"data/first-{rows}.db"
    if not big.exists():
        make_slice(SOURCE, big, "calls", rows, "created_date")
    kept = ROOT / f"data/truth-{part}.json"
    saved = json.loads(kept.read_text()) if kept.exists() else {}
    for name, sql in load(ROOT / f"study/queries_{part}.sql"):
        got = saved.setdefault(name, {})
        if any(not p["finished"] and int(n) < rows for n, p in got.items()):
            continue
        p = run(big, sql, rows, CAP, 7, count=False)
        got[str(rows)] = {"ms": round(p.ms, 3), "finished": p.finished, "plan": plan(big, sql)}
        print(f"{rows:>9,}  {name:44}{p.ms:12.2f}{'' if p.finished else '  stopped'}", flush=True)
        kept.write_text(json.dumps(saved, indent=1))


def power_law(points):
    """Baseline: a line on log paper through all the timings."""
    xy = [(math.log(p.rows), math.log(max(p.ms, 1e-3))) for p in points]
    mx, my = (sum(v[i] for v in xy) / len(xy) for i in (0, 1))
    slope = sum((x - mx) * (y - my) for x, y in xy) / sum((x - mx) ** 2 for x, _ in xy)
    return lambda n: math.exp(my + slope * (math.log(n) - mx))


def real_crossing(small, large):
    """Where the measured times really pass the limit, between two sizes on log paper."""
    seen = [(p.rows, p.ms) for p in small] + [(int(n), p["ms"]) for n, p in large.items()]
    seen.sort()
    for (n0, t0), (n1, t1) in zip(seen, seen[1:]):
        if t0 < LIMIT <= t1:
            return round(math.exp(math.log(n0) + math.log(n1 / n0) * math.log(LIMIT / t0) / math.log(t1 / t0)))
    return seen[0][0] if seen[0][1] >= LIMIT else None


def score(part: str, biggest: int = 128_000, top: int = 2_000_000) -> None:
    real = json.loads((ROOT / f"data/truth-{part}.json").read_text())
    real = {k: {n: p for n, p in q.items() if biggest < int(n) <= top} for k, q in real.items()}
    start = time.time()
    found, _, _ = check(SOURCE, "calls", load(ROOT / f"study/queries_{part}.sql"), LIMIT, top, "created_date", biggest)
    took = time.time() - start
    rows, off = [], {k: [] for k in ("plancliff", "in proportion to rows", "power law on timings", "same as now")}
    verdicts = {k: [0, 0] for k in off}
    for f in found:
        big = real[f.name].get(str(top))
        done = [p for p in f.points if p.finished]
        last = done[-1]
        guess = {"plancliff": f.at_target, "in proportion to rows": last.ms * top / last.rows, "power law on timings": power_law(done)(top), "same as now": last.ms}
        crossed = real_crossing(f.points, real[f.name])
        slow = crossed is not None
        for k, v in guess.items():
            verdicts[k][0] += (v >= LIMIT or f.points[-1].ms >= LIMIT) == slow
            verdicts[k][1] += 1
        row = {"query": f.name, "growth": f.growth, "sure": f.sure, "notes": f.notes, "forecast_ms": round(f.at_target, 2), "range_ms": [round(f.low, 2), round(f.high, 2)],
               "real_ms": big["ms"] if big and big["finished"] else None, "real_over_ms": None if big and big["finished"] else CAP * 1000,
               "forecast_cliff": f.crosses if f.crosses and f.crosses <= top else None, "forecast_cliff_range": [f.crosses_low, f.crosses_high], "real_cliff": crossed,
               "slices": [[p.rows, round(p.ms, 3), p.work, p.finished] for p in f.points], "large": [[int(n), p["ms"], p["finished"]] for n, p in real[f.name].items()],
               "curve": [[n, round(t, 3)] for n, t in f.curve], "plan": f.plans[-1][1], "sql": f.sql,
               "same_plan_at_top": None if not big else big["plan"] == f.plans[-1][1]}
        if big and big["finished"]:
            for k, v in guess.items():
                off[k].append(math.exp(abs(math.log(max(v, .01) / max(big["ms"], .01)))))
            row["times_off"] = {k: round(v[-1], 2) for k, v in off.items()}
        rows.append(row)
    cliffs = [r for r in rows if r["real_cliff"] and r["forecast_cliff"] and r["real_cliff"] > biggest]
    out = {"target_rows": top, "limit_ms": LIMIT, "biggest_slice": biggest, "seconds": round(took, 1), "queries": len(rows), "finished_at_target": len(off["plancliff"]),
           "typical_times_off": {k: round(median(v), 2) for k, v in off.items()}, "worst_times_off": {k: round(max(v), 1) for k, v in off.items()},
           "within_2x": {k: sum(x <= 2 for x in v) for k, v in off.items()}, "right_verdict": {k: v[0] for k, v in verdicts.items()},
           "real_inside_range": sum(r["real_ms"] is not None and r["range_ms"][0] <= r["real_ms"] <= r["range_ms"][1] for r in rows),
           "cliffs_beyond_slices": [{"query": r["query"], "forecast": r["forecast_cliff"], "real": r["real_cliff"]} for r in cliffs], "rows": rows}
    (ROOT / f"study/{part}-{biggest}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    for r in rows:
        print(f"{r['query']:44}{r['forecast_ms']:>12} {str(r['range_ms']):26} real {r['real_ms']}  cliff {r['forecast_cliff']} real {r['real_cliff']} {r['sure']} sameplan={r['same_plan_at_top']}")


if __name__ == "__main__":
    truth(sys.argv[2], int(sys.argv[3])) if sys.argv[1] == "truth" else score(sys.argv[2], *map(int, sys.argv[3:5]))
