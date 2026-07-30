"""Fetch Wayback UNiiQA+ and parse models."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "e2v"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 Chrome/122"})

URL = (
    "https://web.archive.org/web/20250216223347id_/"
    "https://www.teledynevisionsolutions.com/products/uniiqa-plus/"
)


def main() -> None:
    r = S.get(URL, timeout=90)
    print(r.status_code, len(r.content))
    (OUT / "uniiqa_wayback.html").write_text(
        r.text[:900000], encoding="utf-8", errors="replace"
    )
    soup = BeautifulSoup(r.text, "html.parser")
    print("tables", len(soup.find_all("table")))
    rows = []
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) >= 5:
            rows.append(cells)
    print("rows", len(rows))
    if rows:
        print("hdr", rows[0])
        for x in rows[1:6]:
            print(x[:8])
    (OUT / "uniiqa_wayback_rows.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    codes = sorted(set(re.findall(r"EV71[A-Z0-9\-]+", r.text)))
    print("codes", len(codes))
    for c in codes:
        print(c)


if __name__ == "__main__":
    main()
