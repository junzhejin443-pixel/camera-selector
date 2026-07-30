"""Probe Gpixel line-scan product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.gpixel.com/en"
RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "gpixel"
RAW.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)

URLS = [
    f"{BASE}/product_tabulation-1111.html",
    f"{BASE}/product_tabulation-1111.html?sid=1137",
    f"{BASE}/product_tabulation-1111.html?sid=1138",
    f"{BASE}/product_tabulation-1143.html",
    f"{BASE}/pro_details_11123.html",  # GL3516
    f"{BASE}/pro_details_11121.html",  # GLT5009BSI
    f"{BASE}/pro_details_11302.html",  # GIR2505
]


def main() -> None:
    for url in URLS:
        print("\n====", url)
        try:
            r = S.get(url, timeout=45)
        except Exception as e:
            print("FAIL", e)
            continue
        print("status", r.status_code, "len", len(r.text))
        safe = re.sub(r"[^\w\-]+", "_", url.split("/")[-1])[:60]
        (RAW / f"probe_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        print("title", title[:100])

        # product cards / links
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "pro_details_" in href or "product_tabulation" in href:
                text = a.get_text(" ", strip=True)[:80]
                links.append((href, text))
        print("detail/tab links", len(links))
        for h, t in links[:25]:
            print(" ", h, "|", t)

        # tables
        tables = soup.find_all("table")
        print("tables", len(tables))
        for ti, t in enumerate(tables[:3]):
            rows = []
            for tr in t.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f" table{ti} rows={len(rows)}")
            for row in rows[:15]:
                print("  ", row[:6])

        # look for spec-like dl/li
        specs = {}
        for row in soup.select(".pro_parameter tr, .parameter tr, .spec tr, table tr"):
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cells) >= 2 and cells[0] and cells[1]:
                specs[cells[0]] = cells[1]
        if specs:
            print("kv sample", list(specs.items())[:12])

        # JSON embeds
        for m in re.finditer(r"(\{[^{}]{20,400}\})", r.text):
            s = m.group(1)
            if "pixel" in s.lower() or "line" in s.lower() or "GL" in s:
                print("json-ish", s[:120])
                break


if __name__ == "__main__":
    main()
