"""Load the monthly files into data/calls.db in the order the calls came in."""
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
out = ROOT / "data/calls.db"
out.unlink(missing_ok=True)
db = sqlite3.connect(out)
db.execute("PRAGMA journal_mode = OFF")
db.execute("PRAGMA synchronous = OFF")
table, *indexes = (ROOT / "study/schema.sql").read_text().split(";\n")
db.execute(table)
for f in sorted((ROOT / "data").glob("311-2020-*.csv")):
    with f.open(newline="") as h:
        rows = csv.reader(h)
        next(rows)
        db.executemany("INSERT OR IGNORE INTO calls VALUES (?,?,?,?,?,?,?,?,?,?,?,nullif(?,''),nullif(?,''))",
                       ([r[0], r[1][:19].replace("T", " "), r[2][:19].replace("T", " "), *r[3:]] for r in rows))
for sql in indexes:
    if sql.strip():
        db.execute(sql)
db.commit()
print(db.execute("SELECT count(*), min(created_date), max(created_date) FROM calls").fetchone(), out.stat().st_size // 1_000_000, "MB")
