"""Read named queries from a file and turn away anything that is not one read-only query."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

NAME = re.compile(r"^\s*--\s*name:\s*(.+?)\s*$", re.I)
STARTS = re.compile(r"(?:\s|--[^\n]*(?:\n|$)|/\*.*?\*/)*(?:SELECT|WITH|VALUES)\b", re.I | re.S)
READS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def split(text: str) -> list[tuple[str, str]]:
    """Statements end with a semicolon. A `-- name: ...` line names the statement after it."""
    found: list[tuple[str, str]] = []
    name, held = "", ""
    for line in text.splitlines():
        if not held.strip() and (m := NAME.match(line)):
            name = m[1]
            continue
        held += line + "\n"
        if sqlite3.complete_statement(held):
            found.append((name or f"query {len(found) + 1}", held.strip().rstrip(";").strip()))
            name, held = "", ""
    if re.sub(r"--.*|/\*.*?\*/", "", held, flags=re.S if "/*" in held else 0).strip():
        found.append((name or f"query {len(found) + 1}", held.strip()))
    seen: dict[str, int] = {}
    out = []
    for name, sql in found:
        if not sql:
            continue
        seen[name] = seen.get(name, 0) + 1
        out.append((name if seen[name] == 1 else f"{name} ({seen[name]})", sql))
    return out


def load(path: Path) -> list[tuple[str, str]]:
    return split(Path(path).read_text(encoding="utf-8"))


def refuse(db: sqlite3.Connection, sql: str) -> str | None:
    """Why this statement cannot be measured, or None if it can."""
    if not STARTS.match(sql):
        return "not a read-only query"
    blocked = []

    def guard(action, a, b, *_):
        if action in READS and not (action == sqlite3.SQLITE_FUNCTION and str(b).lower() == "load_extension"):
            return sqlite3.SQLITE_OK
        blocked.append(action)
        return sqlite3.SQLITE_DENY

    db.set_authorizer(guard)
    try:
        db.execute("EXPLAIN " + sql).fetchall()
    except (sqlite3.Error, sqlite3.Warning) as e:
        return "not a read-only query" if blocked else str(e)
    finally:
        db.set_authorizer(None)
    return None
