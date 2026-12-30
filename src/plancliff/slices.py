"""Copy the first rows of one table, and all of the others, into small databases."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def open_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


def tables(db: sqlite3.Connection, schema: str = "main") -> dict[str, str]:
    rows = db.execute(f"SELECT name, sql FROM {quote(schema)}.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND sql IS NOT NULL")
    return dict(rows.fetchall())


def make_slice(source: Path, target: Path, table: str, rows: int, order: str | None = None) -> int:
    """Build `target` with the first `rows` rows of `table`. Indexes and other tables are copied whole. Returns the rows copied."""
    db = sqlite3.connect(target, uri=True)
    try:
        db.execute("PRAGMA journal_mode = OFF")
        db.execute("PRAGMA synchronous = OFF")
        db.execute("ATTACH ? AS src", (f"{Path(source).resolve().as_uri()}?mode=ro",))
        found = tables(db, "src")
        if table not in found:
            raise ValueError(f"no table named {table}")
        for name, sql in found.items():
            if sql.upper().startswith("CREATE VIRTUAL"):
                raise ValueError(f"virtual table {name} is not supported")
            db.execute(sql)
            columns = ", ".join(quote(c[1]) for c in db.execute(f"PRAGMA src.table_xinfo({quote(name)})") if c[6] == 0)
            limit = f" ORDER BY {quote(order) if order else 'rowid'} LIMIT {int(rows)}" if name == table else ""
            if limit and not order and "WITHOUT ROWID" in sql.upper():
                limit = f" LIMIT {int(rows)}"
            db.execute(f"INSERT INTO main.{quote(name)} ({columns}) SELECT {columns} FROM src.{quote(name)}{limit}")
        for (sql,) in db.execute("SELECT sql FROM src.sqlite_master WHERE type IN ('index', 'view') AND sql IS NOT NULL ORDER BY type").fetchall():
            db.execute(sql)
        db.execute("ANALYZE main")  # a bare ANALYZE would also touch the source
        db.commit()
        return db.execute(f"SELECT count(*) FROM main.{quote(table)}").fetchone()[0]
    finally:
        db.close()
