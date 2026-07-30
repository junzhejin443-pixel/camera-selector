"""Probe Teledyne DALSA / Vision Solutions for area-scan camera data."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "dalsa_probe"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

URLS = [
    "https://www.teledynedalsa.com/en/products/imaging/cameras/camera-selector",
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/",
    "https://www.teledynevisionsolutions.com/brands/teledyne-dalsa/",
    "https://www.teledynedalsa.com/en/products/imaging/cameras/",
    "https://www.teledynedalsa.com/imaging/products/cameras",
    "https://www.teledynedalsa.com/en/products/imaging/cameras/genie-nano/",
    "https://www.teledynedalsa.com/en/products/imaging/cameras/falcon/",
    "https://www.teledynedalsa.com/en/products/imaging/cameras/genie/",
]


def main() -> None:
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40, allow_redirects=True)
        except Exception as e:
            print("ERR", type(e).__name__, e)
            continue
        cf = "Just a moment" in r.text
        print(r.status_code, len(r.content), "CF" if cf else "ok", r.url[:110])
        name = re.sub(r"[^\w]+", "_", u)[-70:]
        (OUT / f"p_{name}").write_bytes(r.content[:800000])
        if r.status_code != 200 or cf:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for pat in [
            r"/api/[^\s\"']+",
            r"[^\s\"']+\.json",
            r"modelselector[^\s\"']*",
            r"camera-selector[^\s\"']*",
            r"Genie|Falcon|Calibir|Piranha|Linea|Nano",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:40], hits[:12], "n", len(hits))
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"genie|falcon|calibir|area|model|selector|camera",
                href + " " + t,
                re.I,
            ):
                links.append((t[:45], href[:120]))
        print("links", len(links))
        for t, h in links[:18]:
            print(" ", t, "->", h)

    # check existing pointgrey model finder for DALSA brands
    pg = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pointgrey" / "model_finder_rows.json"
    if pg.exists():
        data = json.loads(pg.read_text(encoding="utf-8"))
        print("\n=== existing model_finder rows", len(data))
        # sample keys
        if data:
            print("keys", list(data[0].keys()) if isinstance(data[0], dict) else type(data[0]))
            # search dalsa-ish
            hits = []
            for row in data:
                s = json.dumps(row, ensure_ascii=False)
                if re.search(r"Genie|Falcon|DALSA|Nano|Piranha|Calibir", s, re.I):
                    hits.append(row)
            print("dalsa-like rows", len(hits))
            if hits:
                print(json.dumps(hits[0], ensure_ascii=False, indent=2)[:800])


if __name__ == "__main__":
    main()
