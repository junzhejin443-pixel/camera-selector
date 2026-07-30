"""Probe Chromasens / Allied Vision line-scan product pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "chromasens"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.alliedvision.com"

URLS = [
    f"{BASE}/en/products/line-scan-cameras",
    f"{BASE}/en/products/line-scan-cameras/allpixa-neo",
    f"{BASE}/en/products/line-scan-cameras/allpixa-neo/10-gige",
    f"{BASE}/en/products/line-scan-cameras/allpixa-neo/cxp",
    f"{BASE}/en/products/line-scan-cameras/evo",
    f"{BASE}/en/products/line-scan-cameras/allpixa-pro",
    f"{BASE}/en/products/line-scan-cameras/allpixa-wave",
    f"{BASE}/en/products/line-scan-cameras/allpixa-swir",
    f"{BASE}/en/products/line-scan-cameras/chromapixa",
    f"{BASE}/en/products/line-scan-cameras/3dpixa",
    f"{BASE}/en/products/line-scan-cameras/camera-selector",
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)


def main() -> None:
    for url in URLS:
        print("\n====", url)
        try:
            r = S.get(url, timeout=50)
        except Exception as e:
            print("FAIL", e)
            continue
        print("status", r.status_code, "len", len(r.text), "final", r.url[:90])
        safe = re.sub(r"[^\w\-]+", "_", url.split("line-scan-cameras")[-1] or "hub")[:50]
        (RAW / f"page{safe or '_hub'}.html").write_text(
            r.text, encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        print("title", title[:100])

        # tables
        tables = soup.find_all("table")
        print("tables", len(tables))
        for ti, t in enumerate(tables[:2]):
            rows = []
            for tr in t.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    rows.append(cells)
            print(f" table{ti} rows={len(rows)}")
            for row in rows[:8]:
                print("  ", row[:8])

        # product links
        links = []
        for a in soup.find_all("a", href=True):
            h, t = a["href"], a.get_text(" ", strip=True)
            if re.search(r"allpixa|3dpixa|chromapixa|line-scan", h, re.I) and t:
                links.append((h, t[:70]))
        seen = set()
        for h, t in links:
            if h not in seen:
                seen.add(h)
                if len(seen) <= 20:
                    print(" link", h[:90], "|", t)

        # models in text
        models = sorted(
            set(
                re.findall(
                    r"\b(?:allPIXA|3DPIXA|chromaPIXA)[\w\s\-/\.]{0,40}",
                    r.text,
                    re.I,
                )
            )
        )
        print("model-ish", models[:15])

        # JSON scripts
        for sc in soup.find_all("script"):
            txt = sc.string or sc.get_text() or ""
            if len(txt) > 200 and re.search(r"resolution|lineRate|allPIXA|camera", txt, re.I):
                print("script len", len(txt), "sample", txt[:120].replace("\n", " "))
                # try find api urls
                for m in re.findall(r"['\"]([^'\"]*(?:api|json|product)[^'\"]*)['\"]", txt)[:10]:
                    if len(m) < 120:
                        print("  api?", m)


if __name__ == "__main__":
    main()
