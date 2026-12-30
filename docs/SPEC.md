# plancliff: spec

**User.** A developer who writes SQL against a small development database and wants to know, before shipping, at what table size a query becomes too slow.

**Core idea.** Copy the first rows of the real table into a series of small SQLite databases that double in size, run each query on every one, fit how its cost grows, and name the table size where it crosses the time limit.

## Acceptance criteria

1. Given a database, a table, a file of queries, a time limit and a target size, it prints for each query: how it grows, the expected time at the target, the row count where it crosses the limit, and the plan step behind it.
2. It never changes the database it is given, and it refuses statements that are not a single read-only query.
3. A lookup by key is reported as safe, a full scan as growing with the table, and a loop inside a loop as growing with the square.
4. Forecasts come with a range. If the growth cannot be told from the small sizes, it says so.
5. A query that runs away on a slice is stopped, and the forecast uses the sizes that finished.
6. Forecast times are checked against real runs on a much larger slice that the fit never saw, on queries not used to design the method, next to simple baselines.

## Out of scope

Other database engines, many users at once, writes and locking, rewriting queries.
