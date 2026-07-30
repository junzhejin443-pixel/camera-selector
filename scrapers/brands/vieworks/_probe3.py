"""Probe Vieworks camera finder_result and product detail pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "vieworks_probe"
BASE = "https://vision.vieworks.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": f"{BASE}/en/camera/finder",
    }
)


def main() -> None:
    # read rangeSlider for POST params
    js_path = next(OUT.glob("js__js_camera_rangeSlider*"), None)
    if not js_path:
        raise FileNotFoundError("rangeSlider js missing")
    js = js_path.read_text(encoding="utf-8", errors="ignore")
    print("=== rangeSlider snippets with finder")
    for m in re.finditer(r".{0,80}finder.{0,200}", js, re.I):
        print(m.group(0).replace("\n", " ")[:250])
        print("---")

    candidates = [
        f"{BASE}/en/camera/finder_result",
        f"{BASE}/cn/camera/finder_result",
        f"{BASE}/camera/finder_result",
        f"{BASE}/en/camera/finder_result?",
        f"{BASE}/en/camera/finder_result/list",
        f"{BASE}/en/camera/finder_result.json",
    ]
    print("\n=== GET finder_result")
    for u in candidates:
        try:
            r = S.get(u, timeout=30)
            print(r.status_code, len(r.content), (r.headers.get("content-type") or "")[:40], u)
            if r.status_code == 200 and len(r.content) > 200:
                name = re.sub(r"[^\w]+", "_", u)[-50:]
                (OUT / f"fr_{name}").write_bytes(r.content[:800000])
                print(" head", r.text[:200].replace("\n", " "))
        except Exception as e:
            print("ERR", e, u)

    # POST common form fields
    post_bodies = [
        {},
        {"type": "area"},
        {"camera_type": "area_scan"},
        {"scan_type": "area"},
        {"page": 1},
        {"resolution_min": 0, "resolution_max": 300, "fps_min": 0, "fps_max": 10000},
    ]
    print("\n=== POST finder_result")
    for body in post_bodies:
        try:
            r = S.post(f"{BASE}/en/camera/finder_result", data=body, timeout=30)
            print(r.status_code, len(r.content), body, r.text[:120].replace("\n", " "))
            if "json" in (r.headers.get("content-type") or "") or r.content[:1] in (b"{", b"["):
                (OUT / f"post_{hash(str(body))}.json").write_bytes(r.content)
                print(" JSON OK", r.text[:300])
        except Exception as e:
            print("ERR", e, body)

    # detail pages known from earlier search
    for pid in [937, 933, 151]:
        for lang in ("en", "cn"):
            u = f"{BASE}/{lang}/camera/area_scan/{pid}"
            r = S.get(u, timeout=30)
            print("\nDETAIL", u, r.status_code, len(r.text))
            if r.status_code != 200:
                continue
            (OUT / f"detail_{lang}_{pid}.html").write_text(r.text, encoding="utf-8", errors="ignore")
            soup = BeautifulSoup(r.text, "html.parser")
            print(" title", (soup.title.string if soup.title else "")[:80])
            # dl / tables / specs
            for table in soup.find_all("table")[:3]:
                rows = table.find_all("tr")
                if len(rows) < 2:
                    continue
                print(" table rows", len(rows))
                for tr in rows[:8]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    print("  ", cells[:6])
            # key value pairs
            text = soup.get_text("\n", strip=True)
            for key in ("Resolution", "Sensor", "Pixel", "Interface", "Frame", "Shutter", "分辨率", "传感器"):
                if key in text:
                    idx = text.find(key)
                    print(" hit", key, text[idx : idx + 80].replace("\n", " | "))

    # parse VC series HTML structure for product blocks
    html = (OUT / "series_en_VC_series.html").read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "html.parser")
    print("\n=== VC series structure")
    for sel in [".product", ".camera", ".list", ".item", ".card", "ul li", ".series-list", "#content"]:
        els = soup.select(sel)
        if els:
            print(sel, len(els))
    # all href with VC-
    for a in soup.find_all("a", href=True):
        t = a.get_text(" ", strip=True)
        if re.search(r"VC-|VP-|VQ-", t) or re.search(r"area_scan/\d+", a["href"]):
            print(" link", t[:50], "->", a["href"][:100])


if __name__ == "__main__":
    main()
