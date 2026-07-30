"""Probe Teledyne Princeton Instruments product pages."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "princeton"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.teledynevisionsolutions.com"

PRODUCTS = [
    "cosmos",
    "blaze",
    "nirvana",
    "sophia",
    "pixis",
    "proem",
    "pi_mte3",
    "pylon",
    "pi_max4",
    "kuro",
    "pylon_ir",
    "scion",
    "lansis",
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)

for slug in PRODUCTS:
    url = f"{BASE}/products/{slug}/?vertical=tvs-princeton-instruments&segment=tvs"
    try:
        r = S.get(url, timeout=50)
    except Exception as e:
        print("FAIL", slug, e)
        continue
    print(f"\n==== {slug} {r.status_code} {len(r.text)}")
    (RAW / f"prod_{slug}.html").write_text(r.text[:500000], encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    print("title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
    tables = soup.find_all("table")
    print("tables", len(tables))
    for ti, t in enumerate(tables[:2]):
        rows = []
        for tr in t.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f" table{ti} n={len(rows)}")
        for row in rows[:8]:
            print("  ", row[:6])
    # specs sections
    text = soup.get_text("\n", strip=True)
    for pat in [r"Resolution", r"Pixel", r"Frame Rate", r"Sensor", r"Interface", r"Read noise"]:
        if re.search(pat, text, re.I):
            m = re.search(pat + r"[^\n]{0,30}\n([^\n]{3,80})", text, re.I)
            if m:
                print(f" {pat}:", m.group(1)[:80])
