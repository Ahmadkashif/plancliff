"""How far off the forecast row counts are, next to the same baselines. Reads and extends study/final-128000.json."""
import json
import math
from pathlib import Path
from statistics import median

path = Path(__file__).resolve().parent.parent / "study/final-128000.json"
d = json.loads(path.read_text())
off = {"plancliff": [], "in proportion to rows": [], "power law on timings": []}
for r in d["rows"]:
    if not r["real_cliff"] or r["real_cliff"] <= d["biggest_slice"]:
        continue
    pts = [(math.log(n), math.log(ms)) for n, ms, _, ok in r["slices"] if ok]
    mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
    slope = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    n, ms = [(n, ms) for n, ms, _, ok in r["slices"] if ok][-1]
    guess = {"plancliff": r["forecast_cliff"], "in proportion to rows": n * d["limit_ms"] / ms, "power law on timings": math.exp(mx + (math.log(d["limit_ms"]) - my) / slope)}
    for k, v in guess.items():
        off[k].append(round(abs(v / r["real_cliff"] - 1), 3))
d["cliff_error"] = {k: {"typical": round(median(v), 3), "worst": max(v), "count": len(v)} for k, v in off.items()}
path.write_text(json.dumps(d, indent=1) + "\n")
print(json.dumps(d["cliff_error"], indent=1))
