"""Fetch Allied Vision /cameradata endpoints for Chromasens families."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "chromasens"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.alliedvision.com/en/products/line-scan-cameras"

# family pages that may host cameradata
FAMILIES = [
    "allpixa-neo/10-gige",
    "allpixa-neo/cxp",
    "evo/allpixa-evo-dxge",
    "evo/allpixa-evo-cxp",
    "allpixa-pro",
    "allpixa-wave",
    "allpixa-swir",
    "chromapixa",
    "3dpixa",
    "evo",
    "allpixa-neo",
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122",
        "Accept": "application/json, text/html, */*",
        "X-Requested-With": "XMLHttpRequest",
    }
)


def main() -> None:
    for fam in FAMILIES:
        for suffix in ["cameradata", "cameradata/", "allsubmenus"]:
            url = f"{BASE}/{fam}/{suffix}"
            try:
                r = S.get(url, timeout=40)
            except Exception as e:
                print("FAIL", url, e)
                continue
            ct = r.headers.get("content-type", "")
            print(f"{r.status_code} {len(r.text):6} {ct[:40]:40} {url}")
            if r.status_code != 200 or len(r.text) < 50:
                continue
            safe = re.sub(r"[^\w\-]+", "_", f"{fam}_{suffix}")[:60]
            path = RAW / f"api_{safe}.txt"
            path.write_text(r.text[:800000], encoding="utf-8", errors="replace")
            # try json
            try:
                data = r.json()
                print("  JSON type", type(data).__name__, end=" ")
                if isinstance(data, dict):
                    print("keys", list(data.keys())[:20])
                    (RAW / f"api_{safe}.json").write_text(
                        json.dumps(data, ensure_ascii=False, indent=2)[:500000],
                        encoding="utf-8",
                    )
                elif isinstance(data, list):
                    print("list", len(data))
                    if data and isinstance(data[0], dict):
                        print("  item keys", list(data[0].keys())[:25])
            except Exception:
                # html partial?
                soup = BeautifulSoup(r.text, "html.parser")
                tables = soup.find_all("table")
                print("  html tables", len(tables), "title-ish", (soup.get_text(" ", strip=True)[:80]))
                if tables:
                    rows = []
                    for tr in tables[0].find_all("tr")[:6]:
                        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                        if any(cells):
                            rows.append(cells)
                    for row in rows:
                        print("   ", row[:8])


if __name__ == "__main__":
    main()
