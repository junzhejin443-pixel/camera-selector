"""Discover all Excelitas PCO camera product URLs."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pco"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.excelitas.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

# Non-camera / line-scan / accessories
SKIP = re.compile(
    r"online-tools|hsr|horizon|software|accessories|adapter|scheimpflug|"
    r"recorder|tdi|line-scan|flim|firmware|\.pdf|\.zip",
    re.I,
)


def get(url: str, **params) -> requests.Response | None:
    try:
        r = SESSION.get(url, params=params or None, timeout=55, allow_redirects=True)
        if r.status_code != 200 or "Just a moment" in r.text:
            print(f"skip {r.status_code} {url} params={params}")
            return None
        return r
    except Exception as e:
        print("FAIL", url, e)
        return None


def extract(html: str, found: set[str]) -> int:
    n0 = len(found)
    for m in re.finditer(r"(?:https://www\.excelitas\.com)?(/product/pco[a-z0-9\-]+)", html, re.I):
        path = m.group(1).lower().rstrip("/")
        if SKIP.search(path):
            continue
        found.add(f"{BASE}{path}/")
    return len(found) - n0


def main() -> None:
    found: set[str] = set()

    # Category pages
    for cat in [
        "scientific-cameras",
        "high-speed-cameras",
        "industrial-cameras",
        "intensified-cameras",
        "pco",
    ]:
        r = get(f"{BASE}/product-category/{cat}")
        if r:
            n = extract(r.text, found)
            print(f"cat {cat}: +{n} total={len(found)}")
            (OUT / f"cat_{cat}_full.html").write_text(r.text, encoding="utf-8", errors="replace")
        time.sleep(0.3)

    # Site search — paginate while new results appear
    queries = [
        "pco camera",
        "pco.edge",
        "pco.panda",
        "pco.dimax",
        "pco.pixelfly",
        "pco.dicam",
        "pco ultraviolet",
        "pco.edge bi",
        "scmos pco",
    ]
    for q in queries:
        for page in range(0, 8):
            # Drupal search often uses page= or page[0]=
            r = get(f"{BASE}/search", keys=q, page=page)
            if not r:
                break
            n = extract(r.text, found)
            print(f"search q={q!r} page={page}: +{n} total={len(found)}")
            if n == 0 and page > 0:
                break
            time.sleep(0.35)

    # Also harvest previously saved HTML
    for f in OUT.glob("*.html"):
        try:
            extract(f.read_text(encoding="utf-8", errors="replace"), found)
        except Exception:
            pass

    cleaned = sorted(found)
    print("TOTAL", len(cleaned))
    for u in cleaned:
        print(" ", u)
    (OUT / "product_urls.json").write_text(json.dumps(cleaned, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
