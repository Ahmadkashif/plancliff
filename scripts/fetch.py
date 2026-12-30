"""Download New York City 311 calls, January to October 2020, one file per month, into data/ (git-ignored)."""
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
COLUMNS = "unique_key,created_date,closed_date,agency,complaint_type,descriptor,incident_zip,bbl,borough,status,community_board,latitude,longitude"
DATA.mkdir(exist_ok=True)
for month in range(1, 11):
    path = DATA / f"311-2020-{month:02}.csv"
    if path.exists():
        continue
    query = urllib.parse.urlencode({
        "$select": COLUMNS, "$order": "created_date,unique_key", "$limit": 1_000_000,
        "$where": f"created_date >= '2020-{month:02}-01T00:00:00' and created_date < '2020-{month + 1:02}-01T00:00:00'"})
    request = urllib.request.Request(f"https://data.cityofnewyork.us/resource/erm2-nwe9.csv?{query}", headers={"User-Agent": "plancliff/0.1"})
    part = path.with_suffix(".part")
    with urllib.request.urlopen(request, timeout=300) as r, part.open("wb") as f:
        while block := r.read(1 << 20):
            f.write(block)
    part.rename(path)
    print(path.name, path.stat().st_size // 1_000_000, "MB", flush=True)
    time.sleep(2)
