"""Probe LUSTER WP API: brands + own products + content shape."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.lusterinc.com"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "luster"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)


def fetch_all(ptype: str, max_pages: int = 20) -> list[dict]:
    items: list[dict] = []
    for page in range(1, max_pages + 1):
        r = S.get(
            f"{BASE}/wp-json/wp/v2/{ptype}",
            params={"per_page": 100, "page": page},
            timeout=90,
        )
        if r.status_code != 200:
            print(f"  stop {ptype} page={page} status={r.status_code}")
            break
        chunk = r.json()
        if not chunk:
            break
        items.extend(chunk)
        total = r.headers.get("X-WP-Total")
        print(f"  {ptype} page={page} n={len(chunk)} total_hdr={total}")
        if len(chunk) < 100:
            break
    return items


def main() -> None:
    r = S.get(f"{BASE}/wp-json/wp/v2/brand", params={"per_page": 100}, timeout=60)
    print("brands", r.status_code, r.headers.get("X-WP-Total"))
    brands = r.json() if r.status_code == 200 else []
    for b in brands:
        print(f"  id={b['id']} slug={b['slug']} name={b['name']} count={b.get('count')}")
    (OUT / "brands.json").write_text(
        json.dumps(brands, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ptypes = [
        "area-scan-camera",
        "high-speed-res",
        "high-speed-camera",
        "high-sensitive",
        "prism-camera",
        "infrared-camera",
        "smart-camera",
    ]
    all_items: list[dict] = []
    for pt in ptypes:
        items = fetch_all(pt)
        for it in items:
            it["_ptype"] = pt
        all_items.extend(items)
        print(f"{pt}: {len(items)}")

    brand_counts: Counter[str] = Counter()
    for it in all_items:
        cl = " ".join(it.get("class_list") or [])
        bm = re.findall(r"brand-([a-z0-9\-]+)", cl)
        key = ",".join(bm) if bm else "none"
        brand_counts[key] += 1
    print("brand combos:")
    for k, v in brand_counts.most_common(30):
        print(f"  {v:4d} {k}")

    own = []
    for it in all_items:
        cl = " ".join(it.get("class_list") or [])
        title = (it.get("title") or {}).get("rendered", "") or ""
        if "brand-luster" in cl or re.search(r"LBAS|LB\d{3,}|凌云", title + cl, re.I):
            own.append(it)
    print("own-ish", len(own))
    for it in own[:40]:
        t = (it.get("title") or {}).get("rendered", "")
        print(f"  [{it.get('_ptype')}] {t} | {it.get('link')}")

    (OUT / "own_candidates.json").write_text(
        json.dumps(
            [
                {
                    "id": it["id"],
                    "title": (it.get("title") or {}).get("rendered"),
                    "link": it.get("link"),
                    "ptype": it.get("_ptype"),
                    "brand": it.get("brand"),
                    "class_list": it.get("class_list"),
                    "slug": it.get("slug"),
                }
                for it in own
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    sample = own[0] if own else all_items[0]
    html = (sample.get("content") or {}).get("rendered") or ""
    (OUT / "sample_content.html").write_text(html, encoding="utf-8")
    print("sample", (sample.get("title") or {}).get("rendered"), "content_len", len(html))
    soup = BeautifulSoup(html, "html.parser")
    print("tables", len(soup.find_all("table")))
    # look for definition lists / param rows
    for sel in [".param", ".spec", ".product-param", "table", "dl", ".info"]:
        n = len(soup.select(sel))
        if n:
            print(f"  sel {sel}: {n}")
    text = soup.get_text("\n", strip=True)
    print("--- text head ---")
    print(text[:2500])

    # also fetch a full product page HTML for richer structure
    if sample.get("link"):
        rr = S.get(sample["link"], timeout=60)
        print("detail page", rr.status_code, len(rr.content))
        if rr.status_code == 200:
            (OUT / "sample_detail.html").write_text(
                rr.text[:800000], encoding="utf-8", errors="replace"
            )
            soup2 = BeautifulSoup(rr.text, "html.parser")
            # look for tables with specs
            for i, tb in enumerate(soup2.find_all("table")[:5]):
                rows = []
                for tr in tb.find_all("tr")[:12]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if any(cells):
                        rows.append(cells)
                if rows:
                    print(f"TABLE {i}:")
                    for row in rows[:8]:
                        print(" ", row)

            # filter terms
            for a in soup2.select("a")[:0]:
                pass
            # class names with param/spec
            classes = Counter()
            for el in soup2.find_all(class_=True):
                for c in el.get("class") or []:
                    if re.search(r"param|spec|info|detail|table|product", c, re.I):
                        classes[c] += 1
            print("interesting classes:", classes.most_common(20))
            text2 = soup2.get_text("\n", strip=True)
            # find resolution-like lines
            for line in text2.splitlines():
                if re.search(
                    r"分辨率|像元|传感器|接口|帧率|快门|靶面|像素|Sensor|Resolution|FPS|Interface|Shutter",
                    line,
                    re.I,
                ):
                    print("SPEC:", line[:120])


if __name__ == "__main__":
    main()
