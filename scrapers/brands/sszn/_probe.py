"""Probe 深视智能 camera series list and detail pages."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "sszn"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.cnsszn.com"

URLS = [
    f"{BASE}/scientific-imaging/high-speed-camera",
    f"{BASE}/scientific-imaging/high-speed-camera/ultra-high-speed-series",
    f"{BASE}/scientific-imaging/high-speed-camera/high-speed-hd-series",
    f"{BASE}/scientific-imaging/high-speed-camera/ultra-hd-series",
    f"{BASE}/scientific-imaging/high-speed-camera/mini-series",
    f"{BASE}/scientific-imaging/high-speed-camera/sh2-series",
    f"{BASE}/scientific-imaging/high-speed-camera/shs-series",
    f"{BASE}/scientific-imaging/high-speed-camera/air-series",
    f"{BASE}/scientific-imaging/scoms-camera",
    f"{BASE}/scientific-imaging/scoms-camera/solis-series-products",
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

for url in URLS:
    print("\n====", url)
    try:
        r = S.get(url, timeout=45)
    except Exception as e:
        print("FAIL", e)
        continue
    print("status", r.status_code, "len", len(r.text))
    safe = re.sub(r"[^\w\-]+", "_", url.split("cnsszn.com")[-1])[:50]
    (RAW / f"page{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(r.text, "html.parser")
    print("title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
    # product links
    for a in soup.find_all("a", href=True):
        h, t = a["href"], a.get_text(" ", strip=True)
        if re.search(r"SH\d|Solis|高速|sCMOS|series|产品", h + t, re.I) and t and 2 < len(t) < 60:
            if "scientific" in h or re.search(r"SH|Solis|相机", t):
                print(" ", h[:90], "|", t)
    tables = soup.find_all("table")
    print("tables", len(tables))
    for ti, t in enumerate(tables[:2]):
        rows = []
        for tr in t.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f" table{ti} n={len(rows)}")
        for row in rows[:10]:
            print("  ", row[:8])
