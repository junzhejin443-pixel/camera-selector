"""Deep probe Vieworks series pages and JS for product data."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "vieworks_probe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://vision.vieworks.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
)

SERIES = [
    "VC_series",
    "VN_series",
    "VNP_series",
    "VP_series",
    "VQ_series",
    "VX_series",
    "VZ_series",
]


def main() -> None:
    for path in [
        "/js/camera/sub.js",
        "/js/camera/rangeSlider.js?v=20260717",
        "/js/camera/main.js",
    ]:
        u = BASE + path
        r = S.get(u, timeout=40)
        print("JS", path, r.status_code, len(r.content))
        (OUT / ("js_" + path.replace("/", "_").replace("?", "_"))).write_text(
            r.text, encoding="utf-8", errors="ignore"
        )
        urls = re.findall(r"[\"'](/[^\"']*(?:camera|finder|product|api|list|data)[^\"']*)[\"']", r.text, re.I)
        print("  path hits", list(dict.fromkeys(urls))[:30])
        ajax = re.findall(r"\.(?:ajax|get|post)\(\s*[\"']([^\"']+)[\"']", r.text, re.I)
        print("  ajax", list(dict.fromkeys(ajax))[:20])
        # any PHP or ASP endpoints
        php = re.findall(r"[\"']([^\"']+\.(?:php|aspx|do|json)[^\"']*)[\"']", r.text, re.I)
        print("  endpoints", list(dict.fromkeys(php))[:20])

    # finder page inline scripts
    finder = S.get(f"{BASE}/en/camera/finder", timeout=40).text
    for m in re.findAll if False else []:
        pass
    # extract large inline scripts
    soup = BeautifulSoup(finder, "html.parser")
    for i, sc in enumerate(soup.find_all("script")):
        t = sc.string or ""
        if len(t) < 200:
            continue
        if any(k in t.lower() for k in ("camera", "finder", "resolution", "vc-", "model")):
            (OUT / f"finder_inline_{i}.js").write_text(t, encoding="utf-8", errors="ignore")
            print("inline", i, "len", len(t))
            print(t[:400].replace("\n", " "))
            urls = re.findall(r"[\"'](/[^\"']+)[\"']", t)
            print("  urls", [u for u in urls if "camera" in u or "ajax" in u or "api" in u][:20])

    # series pages
    for ser in SERIES:
        for lang in ("en", "cn"):
            u = f"{BASE}/{lang}/camera/area_scan/{ser}"
            r = S.get(u, timeout=40)
            print("\nSERIES", ser, lang, r.status_code, len(r.text))
            (OUT / f"series_{lang}_{ser}.html").write_text(r.text, encoding="utf-8", errors="ignore")
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            # tables
            tables = soup.find_all("table")
            print(" tables", len(tables))
            for ti, t in enumerate(tables[:2]):
                rows = t.find_all("tr")
                print(f"  t{ti} rows={len(rows)}")
                if rows:
                    print("   h", [c.get_text(" ", strip=True)[:25] for c in rows[0].find_all(["th", "td"])][:12])
                if len(rows) > 1:
                    print("   r1", [c.get_text(" ", strip=True)[:25] for c in rows[1].find_all(["th", "td"])][:12])
            # product model links
            models = set(re.findall(r"\b(?:VC|VN|VP|VQ|VX|VZ|VS|VH|VT|VTDI)[-_][A-Z0-9]+", r.text, re.I))
            print(" models", len(models), list(models)[:12])
            # detail links like /en/camera/area_scan/933
            details = set(re.findall(r"/(?:en|cn)/camera/area_scan/\d+", r.text))
            print(" details", len(details), list(details)[:10])
            # product cards
            for a in soup.find_all("a", href=True):
                if re.search(r"area_scan/\d+|product", a["href"]):
                    print("  a", a.get_text(" ", strip=True)[:40], a["href"][:80])


if __name__ == "__main__":
    main()
