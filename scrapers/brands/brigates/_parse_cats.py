"""Parse saved category HTML tables."""
from pathlib import Path
from bs4 import BeautifulSoup
import re

RAW = Path("scrapers/storage/raw/brigates")
for name in [
    "cat_tdi_camera.html",
    "cat_tdi_sensor.html",
    "cat_xray_line_sensor.html",
    "cat_xray_line_module.html",
]:
    p = RAW / name
    if not p.exists():
        print("missing", name)
        continue
    soup = BeautifulSoup(p.read_text(encoding="utf-8"), "html.parser")
    print("\n====", name)
    # product links with model
    for a in soup.find_all("a", href=True):
        if re.search(r"/\d+\.html", a["href"]):
            t = a.get_text(" ", strip=True)
            if t and len(t) < 80:
                print("link", a["href"], t)
    for ti, table in enumerate(soup.find_all("table")):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f"table{ti} rows={len(rows)}")
        for r in rows:
            # skip filter junk rows
            if any("筛选" in c for c in r):
                continue
            print(" ", r[:8])
