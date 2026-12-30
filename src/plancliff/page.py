"""One self-contained page: each query is a stretch of ground that ends in a cliff."""
from __future__ import annotations

import math
from html import escape

W, LEFT, RIGHT = 560, 8, 552
CSS = """
:root{--sky:#d5e6f3;--ink:#13212e;--soft:#3f5568;--rock:#2f4356;--rock2:#6f8598;--flag:#c4361b;--sea:#9cc3de;--line:#a9c4d8}
*{box-sizing:border-box}body{margin:0;background:var(--sky);color:var(--ink);font:16px/1.5 "DejaVu Sans",Verdana,Geneva,sans-serif}
main{max-width:1080px;margin:0 auto;padding:44px 24px 72px}
h1{font-size:clamp(27px,4.6vw,42px);line-height:1.14;letter-spacing:-.025em;margin:0 0 14px;max-width:24ch}
p{max-width:68ch;margin:0 0 14px}.soft{color:var(--soft)}
.key{display:flex;flex-wrap:wrap;gap:8px 26px;margin:22px 0 6px;font-size:14px;align-items:center}.key svg{height:26px;width:44px;margin-right:8px;vertical-align:middle}
.q{display:grid;grid-template-columns:250px 1fr 210px;gap:4px 22px;align-items:center;padding:12px 0;border-top:1px solid var(--line)}
.q h3{margin:0;font-size:15px;line-height:1.35;font-weight:700}.q .g{font-size:13px;color:var(--soft)}.q .v{font-size:14px;line-height:1.45}.q .v b{font-variant-numeric:tabular-nums}
.q svg{display:block;width:100%;height:auto}
h2{font-size:23px;letter-spacing:-.01em;margin:52px 0 8px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14.5px;font-variant-numeric:tabular-nums}
th,td{padding:9px 10px;text-align:right;border-bottom:1px solid var(--line)}th:first-child,td:first-child{text-align:left;padding-left:0}thead th{border-bottom:2px solid var(--ink);vertical-align:bottom}
tr.us{font-weight:700}
footer{margin-top:44px;font-size:13.5px;color:var(--soft)}
@media(max-width:820px){main{padding:28px 16px 48px}.q{grid-template-columns:1fr;gap:6px}}
"""


def count(n: float) -> str:
    return f"{n / 1e6:.2f}".rstrip("0").rstrip(".") + " million" if n >= 1e6 else f"{round(n / 1000):,},000" if n >= 10_000 else f"{round(n, -2):,.0f}"


def clock(ms: float) -> str:
    return "under 1 ms" if ms < 1 else f"{ms:.0f} ms" if ms < 1000 else f"{ms / 1000:.1f} s"


def ground(cliff: float | None, real: float | None, top: int, seen: int, low: float | None = None, high: float | None = None, label: str = "") -> str:
    """Rows run left to right on a log scale from 1,000 to `top`."""
    def x(n: float) -> float:
        return LEFT + (RIGHT - LEFT) * (math.log(min(max(n, 1000), top)) - math.log(1000)) / (math.log(top) - math.log(1000))
    edge = x(cliff) if cliff else RIGHT
    out = [f'<svg viewBox="0 0 {W} 62" role="img" aria-label="{escape(label)}">', f'<rect x="{LEFT}" y="50" width="{RIGHT - LEFT}" height="8" fill="var(--sea)"/>']
    foot = min(edge + 9, RIGHT)
    out.append(f'<path d="M{LEFT} 58V26H{edge:.1f}L{edge + (foot - edge) * .5:.1f} 40L{foot:.1f} 58Z" fill="var(--rock)"/>')
    s = min(x(seen), edge)
    out.append(f'<rect x="{LEFT}" y="26" width="{s - LEFT:.1f}" height="5" fill="var(--rock2)"/>')
    if real:
        r = x(real)
        side = -1 if r > W - 30 else 1
        out.append(f'<path d="M{r:.1f} 58V6" stroke="var(--flag)" stroke-width="2"/><path d="M{r:.1f} 6h{side * 15}l{-side * 4} 5l{side * 4} 5h{-side * 15}z" fill="var(--flag)"/>')
    return "".join(out) + "</svg>"


def strip(r: dict, d: dict) -> str:
    cliff, real, top = r["forecast_cliff"], r["real_cliff"], d["target_rows"]
    if cliff and real:
        beyond = real > d["biggest_slice"]
        say = f"Forecast <b>{count(cliff)}</b> rows<br>Real <b>{count(real)}</b> rows" if beyond else f"Already too slow near <b>{count(real)}</b> rows"
    elif cliff or real:
        say = f"Forecast <b>{count(cliff) if cliff else 'no cliff'}</b><br>Real <b>{count(real) if real else 'no cliff'}</b>"
    else:
        say = f"No cliff. <b>{clock(r['real_ms'])}</b> at {count(top)} rows"
    label = f"{r['query']}: forecast cliff {count(cliff) if cliff else 'none'}, real {count(real) if real else 'none'}"
    return f'<div class="q"><div><h3>{escape(r["query"][0].upper() + r["query"][1:])}</h3><span class="g">{escape(r["growth"])}</span></div>{ground(cliff, real, top, d["biggest_slice"], label=label)}<div class="v">{say}</div></div>'


def page(d: dict, live=None, limit: float = 200, target: int = 1_000_000) -> str:
    rows = sorted(d["rows"], key=lambda r: (r["real_cliff"] is None, r["real_cliff"] or 0, r["query"]))
    e, off, right = d["cliff_error"], d["typical_times_off"], d["right_verdict"]
    names = {"plancliff": "plancliff", "power law on timings": "Power law through the timings", "in proportion to rows": "Twice the rows, twice the time", "same as now": "Same as on the largest slice"}
    table = "".join(f'<tr{" class=us" if k == "plancliff" else ""}><td>{v}</td><td>{right[k]} of {d["queries"]}</td><td>{f"{e[k]['typical']:.0%}" if k in e else "none given"}</td>'
                    f'<td>{f"{e[k]['worst']:.0%}" if k in e else "none given"}</td><td>{off[k]:.2f}×</td><td>{d["worst_times_off"][k]:.1f}×</td></tr>' for k, v in names.items())
    beyond = e["plancliff"]["count"]
    mine = ""
    if live:
        from .cli import span, verdict
        body = "".join(f"<tr><td>{escape(f.name)}</td><td>{escape(f.growth)}</td><td>{count(f.crosses) if verdict(f, target) == 'cliff' else 'none'}</td><td>{span(f.at_target)}</td></tr>" for f in live)
        mine = f"""<h2>The run you just did</h2><p>These numbers come from the demo command on this computer, on a made-up shop table of 32,000 rows, planning for 1 million.</p>
<div class="scroll"><table><thead><tr><th>Query</th><th>Growth</th><th>Cliff, rows</th><th>Time at 1 million</th></tr></thead><tbody>{body}</tbody></table></div>"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>plancliff</title><style>{CSS}</style></head><body><main>
<h1>Where each query falls off, seen from {d["biggest_slice"]:,} rows</h1>
<p>Sixteen queries on New York City 311 calls. Each was run on small copies of the table, up to {d["biggest_slice"]:,} rows. The cliff is where the forecast says it will pass {d["limit_ms"]:.0f} ms. The flag is where it really did, measured up to {count(d["target_rows"])} rows.</p>
<div class="key"><span><svg viewBox="0 0 44 26"><path d="M0 26V8H28L36 26Z" fill="var(--rock)"/><rect y="8" width="16" height="4" fill="var(--rock2)"/></svg>Forecast, pale top is the part that was run</span><span><svg viewBox="0 0 44 26"><path d="M14 26V2" stroke="var(--flag)" stroke-width="2"/><path d="M14 2h15l-4 5l4 5h-15z" fill="var(--flag)"/></svg>Where it really got too slow</span></div>
<p class="soft" style="font-size:14px">Left edge 1,000 rows, right edge {count(d["target_rows"])}, each step to the right multiplies the rows. Where a query was already too slow on a small copy, the cliff is drawn at that copy's size.</p>
{"".join(strip(r, d) for r in rows)}
<h2>Against simpler guesses</h2>
<p>All {beyond} cliffs that lay beyond the small copies were forecast. The two simplest guesses place those cliffs just as well. The difference is small: plancliff called all sixteen queries right, and each simple guess got one wrong.</p>
<div class="scroll"><table><thead><tr><th>Method</th><th>Right on slow or not</th><th>Cliff position, typical error</th><th>Cliff position, worst</th><th>Time at 2 million, typical error</th><th>Time, worst</th></tr></thead><tbody>{table}</tbody></table></div>
{mine}<footer>Data: 311 Service Requests, NYC Open Data. SQLite on one desktop computer, warm cache, one user. Fixed arithmetic, no model used.</footer></main></body></html>
"""
