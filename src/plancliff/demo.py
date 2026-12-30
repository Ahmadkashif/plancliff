"""A made-up table of shop orders, so the demo needs no download."""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path

QUERIES = """
-- name: one order by key
SELECT * FROM orders WHERE id = 500;
-- name: latest 20 orders
SELECT id, placed FROM orders ORDER BY placed DESC LIMIT 20;
-- name: orders per shop
SELECT shop, count(*), sum(cents) FROM orders GROUP BY shop;
-- name: dearest 20 orders
SELECT id, cents FROM orders ORDER BY cents DESC LIMIT 20;
-- name: search the notes
SELECT count(*) FROM orders WHERE note LIKE '%gift%';
-- name: orders with a later one from the same customer
SELECT count(*) FROM orders a WHERE EXISTS (SELECT 1 FROM orders b WHERE b.customer = a.customer AND b.placed > a.placed);
"""


def build(path: Path, rows: int = 32_000, seed: int = 7) -> None:
    rng = random.Random(seed)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, placed TEXT, customer INTEGER, shop TEXT, cents INTEGER, note TEXT)")
    db.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", (
        (i, f"2025-{1 + i * 12 // (rows + 1):02}-{1 + i % 28:02} {i % 24:02}:{i % 60:02}", rng.randrange(1, rows // 4), f"shop {rng.randrange(40)}",
         int(rng.lognormvariate(8, 1)), rng.choice(["", "", "", "gift wrap please", "leave at the door", "call before delivery"])) for i in range(1, rows + 1)))
    db.execute("CREATE INDEX orders_placed ON orders(placed)")
    db.commit()
    db.close()
