import json
import math
import socket
import sqlite3
from pathlib import Path

import pytest

from plancliff import demo
from plancliff.check import check, sizes
from plancliff.cli import main, span
from plancliff.forecast import crossing, fit, forecast, settle
from plancliff.measure import Point, run
from plancliff.page import page
from plancliff.queries import refuse, split
from plancliff.slices import make_slice

ROOT = Path(__file__).resolve().parent.parent
SIZES = [1000 * 2 ** i for i in range(8)]


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "shop.db"
    demo.build(path, 16_000)
    return path


@pytest.fixture(scope="module")
def found(shop):
    got, refused, rows = check(shop, "orders", split(demo.QUERIES), 200, 1_000_000)
    assert not refused and rows == 16_000
    return {f.name: f for f in got}


def points(work, price=1e-5):
    return [Point(n, work(n) * price, int(work(n))) for n in SIZES]


def guess(work, plans=None, limit=200, target=2_000_000, sql="SELECT 1", pts=None):
    return forecast("q", sql, pts or points(work), plans or [(1000, ["SCAN t"])], limit, target)


# 1 and 3. What each kind of query is told

def test_lookup_scan_and_loop(found):
    assert found["one order by key"].growth == "stays flat" and found["one order by key"].crosses is None
    assert found["latest 20 orders"].growth == "stays flat"
    assert found["search the notes"].growth == "grows with the table"
    assert found["orders with a later one from the same customer"].growth == "grows with the square of the table"


def test_text_report_has_every_part(shop, tmp_path, capsys):
    q = tmp_path / "q.sql"
    q.write_text("-- name: loop\nSELECT count(*) FROM orders a WHERE EXISTS (SELECT 1 FROM orders b WHERE b.customer = a.customer AND b.placed > a.placed);")
    assert main(["check", str(shop), "--table", "orders", "--queries", str(q), "--order", "placed", "--biggest", "4000"]) == 1
    out = capsys.readouterr().out
    assert "CLIFF" in out and "square" in out and "passes 200 ms at about" in out and "at 160,000 rows" in out and "CORRELATED" in out


# 2. The database is left alone

def test_source_is_not_changed(shop):
    before = shop.read_bytes()
    check(shop, "orders", split(demo.QUERIES)[:3], 200, 50_000, biggest=2000)
    assert shop.read_bytes() == before
    assert sorted(p.name for p in shop.parent.iterdir()) == ["shop.db"]


@pytest.mark.parametrize("sql", ["DELETE FROM orders", "UPDATE orders SET cents = 0", "DROP TABLE orders", "CREATE TABLE x (a)", "PRAGMA journal_mode = WAL",
                                 "ATTACH 'other.db' AS o", "SELECT load_extension('x')", "SELECT 1; DELETE FROM orders", "VACUUM", "SELECT * FROM nothing", "not sql",
                                 "WITH a AS (SELECT 1) INSERT INTO orders (id) SELECT * FROM a"])
def test_only_single_reads_are_run(shop, sql):
    db = sqlite3.connect(shop)
    assert refuse(db, sql)
    assert refuse(db, "WITH a AS (SELECT * FROM orders) SELECT count(*) FROM a") is None


def test_slice_takes_the_first_rows_and_keeps_the_rest(tmp_path):
    src = tmp_path / "s.db"
    db = sqlite3.connect(src)
    db.executescript('CREATE TABLE "my log" (at TEXT, v INT, twice INT AS (v * 2)); CREATE TABLE other (x); CREATE INDEX i ON "my log"(v); CREATE VIEW vw AS SELECT v FROM "my log";')
    db.executemany('INSERT INTO "my log" (at, v) VALUES (?, ?)', [(f"{9 - i}", i) for i in range(10)])
    db.executemany("INSERT INTO other VALUES (?)", [(i,) for i in range(5)])
    db.commit()
    assert make_slice(src, tmp_path / "t.db", "my log", 3, "at") == 3
    out = sqlite3.connect(tmp_path / "t.db")
    assert sorted(out.execute('SELECT v, twice FROM "my log"')) == [(7, 14), (8, 16), (9, 18)]
    assert out.execute("SELECT count(*) FROM other").fetchone() == (5,)
    assert out.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('i', 'vw')").fetchone() == (2,)


# 4. Shapes, ranges, and saying when it cannot tell

@pytest.mark.parametrize("work, shape", [(lambda n: 50_000, "flat"), (lambda n: 4000 + 900 * math.log2(n), "log"), (lambda n: 7 * n, "linear"),
                                         (lambda n: 3000 + 7 * n, "linear"), (lambda n: 5 * n + 0.2 * n * n, "square")])
def test_shapes(work, shape):
    name, f, worst = fit([(n, work(n)) for n in SIZES])
    assert name == shape and worst < 0.05
    assert f(2_000_000) == pytest.approx(work(2_000_000), rel=0.1)


def test_a_query_that_levels_off_is_not_drawn_as_a_climb():
    f = guess(lambda n: 40 * min(n, 10_000))
    assert f.growth == "stays flat" and f.crosses is None and any("levels off" in n for n in f.notes)


def test_only_the_current_plan_is_used():
    work = lambda n: 7 * n if n < 8000 else 400 * n
    f = guess(work, [(1000, ["SEARCH t"]), (8000, ["SCAN t"])])
    assert f.at_target == pytest.approx(400 * 2_000_000 * 1e-5, rel=0.05)
    assert any("changed its plan at 8,000" in n for n in f.notes)


def test_forecast_sits_in_its_range_and_crossing_agrees():
    f = guess(lambda n: 10 * n, limit=100)
    assert f.low < f.at_target < f.high
    assert f.crosses == pytest.approx(1_000_000, rel=0.02) and f.crosses_low < f.crosses < f.crosses_high


def test_wild_growth_is_called_unsure():
    wild = [Point(n, w * 1e-5, w) for n, w in zip(SIZES, [9000, 90_000, 20_000, 700_000, 60_000, 5_000_000, 90_000, 30_000_000])]
    f = guess(None, pts=wild)
    assert not f.sure and f.notes


def test_two_sizes_are_not_enough_to_be_sure():
    f = guess(None, pts=points(lambda n: 7 * n)[:2])
    assert not f.sure


def test_crossing():
    assert crossing(lambda n: n / 1000, 200, 1, 10 ** 7) == pytest.approx(200_000, rel=1e-6)
    assert crossing(lambda n: 5, 200, 1, 10 ** 7) is None


# 5. Runaway queries

def test_runaway_query_is_stopped(shop):
    p = run(shop, "SELECT count(*) FROM orders a, orders b, orders c", 16_000, stop_after=0.2)
    assert not p.finished


def test_forecast_after_a_stop_uses_what_finished():
    pts = points(lambda n: 0.5 * n * n)[:5] + [Point(32_000, 1500, 10 ** 8, False)]
    f = guess(None, pts=pts, limit=300)
    assert len(f.used) == 5 and "square" in f.growth and any("stopped at 32,000" in n for n in f.notes)


def test_nothing_finished():
    f = guess(None, pts=[Point(1000, 1500, 10 ** 8, False)])
    assert f.growth == "unknown" and f.crosses == 1000 and not f.sure


# Reading files, bad input, the page

def test_split_names_and_semicolons_in_text():
    got = split("-- name: a\nSELECT ';' ;\n\n-- a note\nSELECT 2;\n-- name: a\nSELECT 3")
    assert [n for n, _ in got] == ["a", "query 2", "a (2)"] and got[0][1] == "SELECT ';'"
    assert split("-- only a note\n") == []


def test_sizes():
    assert sizes(10 ** 6) == SIZES and sizes(3000) == [375, 750, 1500, 3000]


def test_bad_input_is_explained(shop, tmp_path, capsys):
    q = tmp_path / "q.sql"
    q.write_text("SELECT 1;")
    text = tmp_path / "notes.txt"
    text.write_text("hello " * 400)
    small = tmp_path / "small.db"
    sqlite3.connect(small).executescript("CREATE TABLE t (a); INSERT INTO t VALUES (1);")
    for args in ([tmp_path / "none.db", "--table", "t"], [text, "--table", "t"], [small, "--table", "t"], [shop, "--table", "nope"],
                 [shop, "--table", "orders", "--order", "nope"], [shop, "--table", "orders", "--limit-ms", "0"]):
        assert main(["check", *map(str, args), "--queries", str(q)]) == 2
        assert capsys.readouterr().err.startswith("plancliff: ")


def test_json_output(shop, tmp_path, capsys):
    q = tmp_path / "q.sql"
    q.write_text("-- name: ok\nSELECT * FROM orders WHERE id = 5;\n-- name: bad\nDELETE FROM orders;")
    assert main(["check", str(shop), "--table", "orders", "--queries", str(q), "--json", "--biggest", "2000"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["queries"][0]["verdict"] == "ok" and d["skipped"] == [{"name": "bad", "reason": "not a read-only query"}]


def test_spans():
    assert [span(x) for x in (0.01, 5, 250, 2500, 600_000, math.nan)] == ["under 0.1 ms", "5.0 ms", "250 ms", "2.5 s", "10 min", "unknown"]


def test_demo_offline(monkeypatch, capsys):
    def no(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(socket, "socket", no)
    assert main(["demo"]) == 0
    assert "Made-up" in capsys.readouterr().out
    html = (ROOT / "demo/index.html").read_text()
    assert "http" not in html and "<script" not in html and "made-up" in html


# 6. The published check

def test_study_names_its_baselines_and_went_far_past_the_fit():
    d = json.loads((ROOT / "study/final-128000.json").read_text())
    assert d["target_rows"] >= 15 * d["biggest_slice"]
    assert {"plancliff", "in proportion to rows", "power law on timings", "same as now"} == set(d["typical_times_off"])
    assert "<svg" in page(d)
