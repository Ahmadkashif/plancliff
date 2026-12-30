# plancliff

A query that is quick on a small development database can become the slowest thing in production once the table grows, and nothing warns the person who wrote it. plancliff runs your queries on small copies of a real table, works out how each one slows down, and names the table size where it becomes a problem.

It works on SQLite and uses plain arithmetic. No model is used.

![Forecast cliffs and real ones for sixteen queries](demo/screenshot.png)

## Quick start

```sh
uv run plancliff demo      # made-up shop table, about 10 seconds, writes demo/index.html
uv run plancliff check app.db --table orders --order created_at --queries queries.sql --target 2000000 --limit-ms 200
```

```
CLIFF  orders per shop
       grows with the table; passes 200 ms at about 595,000 rows (between 370,000 and 805,000)
       at 1.0 million rows: 349 ms, range 252 ms to 582 ms
       plan: SCAN orders
```

Put `-- name: ...` above a query to name it. `--json` prints everything. The exit code is 1 if a query will pass the limit, so it can run in a build.

## How it works

1. **Slice.** It copies the first rows of the growing table into eight small databases that double in size, with the same indexes. Other tables are copied whole. Your database is opened read-only, and anything that is not a single read is refused.
2. **Run.** Each query runs on each slice. SQLite's own instruction count is recorded as well as the time, because the count does not wobble when the computer is busy.
3. **Watch the plan.** If SQLite changes its plan at some size, only the sizes after that are used. In one development query the work per row jumped from 7 to 406 instructions at 8,000 rows for this reason.
4. **Fit.** It picks the simplest shape that matches the counts: flat, slowly rising, in line with the table, or with its square. Then it turns instructions into time and finds where the limit is crossed.
5. **Give a range**, and say so when it is unsure.

## Measured results

Data: 2.5 million New York City 311 calls from January to October 2020, in the order they came in. Forecasts used at most 128,000 rows and were checked at 2 million, almost 16 times further, with a limit of 200 ms.

Sixteen queries, written after the method was frozen:

| Method | Right on slow or not | Cliff position, typical error (worst) | Time at 2 million, typical error (worst) |
|---|---|---|---|
| plancliff | 16 of 16 | 5% (16%) | 1.13x (4.5x) |
| Power law through the timings | 15 of 16 | 4% (23%) | 1.11x (1.9x) |
| Twice the rows, twice the time | 15 of 16 | 4% (17%) | 1.28x (24.1x) |
| Same as on the largest slice | 9 of 16 | none given | 14.87x (23.5x) |

Cliff position is scored on the 7 queries whose cliff lay beyond the slices. Times are scored on the 12 queries that finished at 2 million rows within 40 seconds.

**The honest reading:** forecasting works, and a simple guess gets most of the way. plancliff's lead is one query in sixteen. Its worst time error is on a query that takes under 1 ms either way. The real time was inside the stated range for 11 of 12.

With slices of only 8,000 rows, checked at 64,000, it is weaker: 15 of 16 right, the same as both simple guesses, with a typical time error of 1.24x (1.42x and 1.35x for them). Its worst was 25 times too high, on a query that takes 0.1 ms. It missed a join that turned slow because the calls per lot kept rising.

### What happened before that

An earlier version was scored on 14 other queries. It did no better than doubling the time with the rows (1.57x against 1.59x), it called 13 of 14 right where that guess called all 14, and it was 20 times off on one, because it fitted the early climb of a query that later levels off. I fixed that, and those queries then counted as development. Both results are in `study/`.

## Limits

- One desktop computer, a warm cache and one user. It says nothing about locks, many users at once or slow disks.
- It assumes that new rows look like old ones. One query slowed down 3.4 times less than forecast, because it depends on what was seen in the first month.
- The query names, limits and the 200 ms line were my choices.
- SQLite only. Other databases choose plans in other ways.
- Virtual tables, such as full-text search, are not supported.

## Reproduce the check

```sh
python scripts/fetch.py && python scripts/build_db.py      # about 480 MB of CSV
for n in 16000 32000 64000 256000 512000 1000000 2000000; do uv run python scripts/study.py truth final $n; done
uv run python scripts/study.py score final && python scripts/cliffs.py
uv run python scripts/study.py score final 8000 64000
uv run pytest
```

Data: [311 Service Requests](https://data.cityofnewyork.us/Social-Services/311-Service-Requests/erm2-nwe9), NYC Open Data. No rows are in this repo. See [DATA_LICENSES.md](DATA_LICENSES.md). The code is MIT.
