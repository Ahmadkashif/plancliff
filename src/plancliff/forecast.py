"""Fit how a query's work grows, then turn work into time.

Work is counted in SQLite instructions. It does not wobble the way timings do, so the shape of the
curve comes from the work, and only the price of one instruction comes from the clock.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .measure import Point

# Slowest growth first: the simplest shape that fits is kept.
SHAPES = {
    "flat": (lambda n: 1.0,),
    "log": (lambda n: 1.0, lambda n: math.log2(n)),
    "linear": (lambda n: 1.0, lambda n: float(n)),
    "square": (lambda n: float(n), lambda n: float(n) * n),
}
CLOSE = 0.05     # a shape fits if it is within 5% of every point used
# Big tables ran up to 1.5 times slower than forecast on the development queries, so the range is stretched by this much.
UNDER, OVER = 1.25, 1.6
LIGHT = 2_000    # below this many instructions a query is too light for the count to matter


@dataclass
class Forecast:
    name: str
    sql: str
    points: list[Point]
    plans: list[tuple[int, list[str]]]                   # row count where each plan was first seen
    growth: str = ""
    shape: str = ""
    at_target: float = 0.0                               # ms
    low: float = 0.0
    high: float = 0.0
    crosses: int | None = None                           # rows where it passes the limit
    crosses_low: int | None = None
    crosses_high: int | None = None
    sure: bool = True
    notes: list[str] = field(default_factory=list)
    used: list[Point] = field(default_factory=list)
    curve: list[tuple[int, float]] = field(default_factory=list)


def solve(points: list[tuple[float, float]], basis) -> list[float] | None:
    """Least squares on relative error with one or two terms. None if a term would be negative."""
    rows = [([f(n) / y for f in basis], 1.0) for n, y in points]
    if len(basis) == 1:
        a = sum(r[0] for r, _ in rows) / sum(r[0] ** 2 for r, _ in rows)
        return [a]
    xx = sum(r[0] ** 2 for r, _ in rows)
    xy = sum(r[0] * r[1] for r, _ in rows)
    yy = sum(r[1] ** 2 for r, _ in rows)
    x, y = sum(r[0] for r, _ in rows), sum(r[1] for r, _ in rows)
    d = xx * yy - xy * xy
    if d <= 1e-12 * xx * yy:
        return None
    a, b = (x * yy - y * xy) / d, (y * xx - x * xy) / d
    if a < 0 <= b:  # no fixed part: grow from nothing
        return [0.0, y / yy]
    return [a, b] if a >= 0 and b >= 0 else None


def fit(points: list[tuple[float, float]]):
    """The simplest shape within 5% of every point, or else the closest one. Returns name, function, worst error."""
    best = None
    for name, basis in SHAPES.items():
        k = solve(points, basis)
        if k is None:
            continue
        def f(n, k=k, basis=basis):
            return sum(a * b(n) for a, b in zip(k, basis))
        worst = max(abs(math.log(f(n) / y)) for n, y in points)
        if worst <= CLOSE:
            return name, f, worst
        if best is None or worst < best[2]:
            best = name, f, worst
    return best


def settle(points: list[tuple[float, float]], fewest: int = 4):
    """Fit, and drop the smallest sizes until a simple shape fits. Small tables can behave differently, such as before a page offset fills up."""
    whole = fit(points)
    for skip in range(len(points) - fewest + 1):
        got = fit(points[skip:])
        if got and got[2] <= CLOSE:
            return *got, skip
    tail = points[-fewest:]
    got = fit(tail) or whole
    return *got, len(points) - len(tail)


def power(points: list[tuple[float, float]]):
    """A straight line on log paper through the last three points."""
    p = [(math.log(n), math.log(y)) for n, y in points[-3:]]
    mx, my = sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p)
    var = sum((x - mx) ** 2 for x, _ in p)
    slope = max(0.0, sum((x - mx) * (y - my) for x, y in p) / var) if var else 1.0
    n0, y0 = points[-1]
    return slope, lambda n: y0 * (n / n0) ** slope


def crossing(f, limit: float, start: int, end: int) -> int | None:
    """Smallest size between start and end where f passes the limit. f must not fall."""
    if f(end) < limit:
        return None
    lo, hi = float(start), float(end)
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if f(mid) < limit else (lo, mid)
    return round(hi)


def forecast(name: str, sql: str, points: list[Point], plans: list[tuple[int, list[str]]], limit: float, target: int) -> Forecast:
    out = Forecast(name, sql, points, plans)
    since = plans[-1][0]
    done = [p for p in points if p.finished]
    used = [p for p in done if p.rows >= since]
    if len(plans) > 1:
        out.notes.append(f"SQLite changed its plan at {since:,} rows")
    if stopped := next((p for p in points if not p.finished), None):
        out.notes.append(f"stopped at {stopped.rows:,} rows after {stopped.ms / 1000:g} s")
    if len(used) < 3:
        out.sure = False
        out.notes.append("fewer than three sizes ran on the current plan")
        used = used if len(used) >= 2 else done
    out.used = used
    if len(used) < 2:
        out.growth, out.shape = "unknown", "unknown"
        out.at_target, out.low, out.high = math.nan, math.nan, math.nan
        out.crosses = next((p.rows for p in points if p.ms >= limit), None)
        return out

    last = used[-1]
    if last.work < LIGHT:
        # Almost no work at any size seen so far. Time is the floor of making a call.
        shape, work, worst = "flat", lambda n: 1.0, 0.0
        slope, bent = 0.0, lambda n: 1.0
        price = [min(p.ms for p in used[-3:])] * 2
    else:
        pairs = [(p.rows, float(max(p.work, 1))) for p in used]
        shape, work, worst, skip = settle(pairs)
        slope, bent = power(pairs)
        if skip and shape == "flat":
            out.notes.append(f"levels off from {used[skip].rows:,} rows")
        heavy = [p for p in used[-3:] if p.work >= LIGHT]
        price = [p.ms / p.work for p in heavy]
        price = [price[-1], price[-1]] if len(price) == 1 else price
    out.shape = shape
    sorts = any("TEMP B-TREE" in line for line in plans[-1][1]) and "LIMIT" not in sql.upper() and shape in ("linear", "square")
    extra = (lambda n: math.log2(max(n, 2)) / math.log2(last.rows)) if sorts else (lambda n: 1.0)
    cost = sorted(price)[len(price) // 2]
    mid = lambda n: work(n) * cost * extra(n)
    lines = [lambda n, g=g, c=c: g(n) * c * extra(n) for g in (work, bent) for c in (min(price) / UNDER, max(price) * OVER)]
    out.at_target = mid(target)
    out.low, out.high = min(f(target) for f in lines), max(f(target) for f in lines)
    if worst > 0.25:
        out.sure = False
        out.notes.append("the growth does not follow a simple curve")
    if out.high > 4 * UNDER * OVER * out.low:
        out.sure = False
        out.notes.append("the two ways of fitting disagree")

    doubling = mid(2 * target) / mid(target) if mid(target) else 1.0
    out.growth = ("stays flat" if doubling < 1.02 else "grows slowly" if doubling < 1.5 else
                  "grows with the table" if doubling < 2.4 else "grows faster than the table" if doubling < 3.4 else "grows with the square of the table")

    far = max(target, last.rows) * 10
    seen = next((p.rows for p in points if p.ms >= limit), None)
    if seen:
        out.crosses = out.crosses_low = out.crosses_high = seen
        out.notes.append("already over the limit in the small sizes")
    else:
        found = [crossing(f, limit, 1, far) for f in lines]
        out.crosses = crossing(mid, limit, last.rows, far)
        out.crosses_low = min((c for c in found if c), default=None)
        out.crosses_high = None if None in found else max(found)
    out.curve = [(n, mid(n)) for n in (round(last.rows * (target / last.rows) ** (i / 24)) for i in range(25))] if target > last.rows else []
    return out
