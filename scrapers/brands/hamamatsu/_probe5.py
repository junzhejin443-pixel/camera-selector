"""Expand series product pages for all type numbers."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
BASE = "https://www.hamamatsu.com"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 Chrome/122", "Accept-Language": "en-US,en;q=0.9"})

URLS = [
    "https://www.hamamatsu.com/eu/en/product/cameras/tdi-cameras/C10000-801.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/board-level-tdi-cameras/C10000-A01.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras/C14300series.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras/C14960series.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-line-scan-cameras/dual-energy-x-ray-line-scan-cameras/C11800series.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-tdi-cameras/C17300series.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-tdi-cameras/C12300series.html",
]


def parse_specs(soup: BeautifulSoup) -> list[dict[str, str]]:
    """One or more type-number blocks (series pages may have tabs/tables)."""
    # collect all tables as key-value maps; split when Type number repeats
    blocks: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) < 2:
            continue
        k, v = cells[0], " | ".join(cells[1:])
        if not k or not v:
            continue
        if re.search(r"type number|type no", k, re.I) and current.get("Type number"):
            blocks.append(current)
            current = {}
        current[k] = v
        # multi-column type rows
        if len(cells) > 2 and re.search(r"type number", k, re.I):
            # sometimes header row of variants
            pass
    if current:
        blocks.append(current)
    return blocks


def main() -> None:
    all_rows = []
    for url in URLS:
        r = S.get(url, timeout=50)
        print("\n===", r.status_code, url)
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        print("title", title[:90])
        # type numbers in page
        types = sorted(set(re.findall(r"C\d{5}(?:-[A-Za-z0-9]+)+|C\d{5}", r.text)))
        types = [t for t in types if not t.startswith("C000")]
        print("types", types)
        # full tables dump
        tables = []
        for tb in soup.find_all("table"):
            rows = []
            for tr in tb.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            if rows:
                tables.append(rows)
        print("tables", len(tables))
        for i, rows in enumerate(tables[:4]):
            print(f" TABLE {i} ({len(rows)} rows)")
            for row in rows[:12]:
                print("  ", row[:8])
        blocks = parse_specs(soup)
        print("kv blocks", len(blocks))
        for b in blocks:
            print("  keys", list(b.keys())[:8], "type", b.get("Type number"))
        mid = re.search(r"(C\d{4,}[^/]*?)(?:\.html)?$", url)
        slug = mid.group(1) if mid else "x"
        (OUT / f"full_{slug}.html").write_text(
            r.text[:600000], encoding="utf-8", errors="replace"
        )
        all_rows.append(
            {
                "url": url,
                "title": title,
                "types": types,
                "tables": tables[:6],
                "blocks": blocks,
            }
        )
    (OUT / "probe5_summary.json").write_text(
        json.dumps(all_rows, ensure_ascii=False, indent=2)[:500000], encoding="utf-8"
    )


if __name__ == "__main__":
    main()
