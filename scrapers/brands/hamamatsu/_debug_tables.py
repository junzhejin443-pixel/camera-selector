"""Debug multi-column tables on key product pages."""
from pathlib import Path
from bs4 import BeautifulSoup
import re

RAW = Path("scrapers/storage/raw/hamamatsu")
files = [
    "full_C14300series.html",
    "full_C14960series.html",
    "full_C11800series.html",
    "full_C12300series.html",
    "full_C17300series.html",
    "full_C10000-801.html",
]
for name in files:
    p = RAW / name
    if not p.exists():
        # try detail_*
        cands = list(RAW.glob(f"*{name.replace('full_','').replace('.html','')}*"))
        print(name, "missing, cands", [c.name for c in cands[:3]])
        continue
    html = p.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    print("\n====", name, "====")
    for ti, table in enumerate(soup.find_all("table")):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue
        print(f"-- table {ti} rows={len(rows)} first_row={rows[0][:6]}")
        for row in rows[:12]:
            print("  ", row[:6])
