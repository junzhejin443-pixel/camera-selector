"""Deep probe JAI camera selection guide JSON and area-scan pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "jai_probe"
BASE = "https://www.jai.com"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/html,*/*",
    }
)


def main() -> None:
    for u in [
        f"{BASE}/handlers/csg.json",
        f"{BASE}/products/camera-selection-guide/",
        f"{BASE}/products/area-scan-cameras/",
        f"{BASE}/products/area-scan-cameras/single-sensor-monochrome/",
        f"{BASE}/products/area-scan-cameras/single-sensor-area-scan-cameras/single-sensor-color/",
        f"{BASE}/products/product-lines/spark-series-single-sensor-area-scan-high-performance/",
        f"{BASE}/products/product-lines/go-series-single-sensor-area-scan-small-size/",
        f"{BASE}/products/product-lines/gox-series-small-size-industrial-area-scan-cameras/",
    ]:
        print("\n===", u)
        try:
            r = S.get(u, timeout=45)
        except Exception as e:
            print("ERR", e)
            continue
        print(r.status_code, len(r.content), (r.headers.get("content-type") or "")[:50])
        name = re.sub(r"[^\w]+", "_", u)[-70:]
        if "json" in (r.headers.get("content-type") or "") or r.content[:1] in (b"{", b"["):
            (OUT / f"{name}.json").write_bytes(r.content)
            try:
                data = r.json()
                print("json type", type(data).__name__)
                if isinstance(data, list):
                    print("len", len(data))
                    if data:
                        print("keys0", list(data[0].keys())[:40] if isinstance(data[0], dict) else data[0])
                        print(json.dumps(data[0], indent=2)[:1500])
                elif isinstance(data, dict):
                    print("keys", list(data.keys())[:30])
                    for k, v in list(data.items())[:8]:
                        if isinstance(v, list):
                            print(f"  {k}: list[{len(v)}]")
                            if v and isinstance(v[0], dict):
                                print("   keys0", list(v[0].keys())[:25])
                                print(json.dumps(v[0], indent=2)[:800])
                        else:
                            print(f"  {k}:", str(v)[:80])
            except Exception as e:
                print("json fail", e)
        else:
            (OUT / f"{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
            soup = BeautifulSoup(r.text, "html.parser")
            print("title", (soup.title.string if soup.title else "")[:80])
            # product links
            links = []
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if re.search(r"/products/[a-z0-9\-]+/?$", href, re.I) and "product-lines" not in href:
                    links.append((a.get_text(" ", strip=True)[:40], href[:120]))
            print("product-ish", len(links))
            for t, h in links[:15]:
                print(" ", t, "->", h)
            models = set(
                re.findall(
                    r"\b(?:SP|GO|GOX|AP|FS|AM|BM|CM|SW)-\d+[A-Z0-9\-]*",
                    r.text,
                    re.I,
                )
            )
            print("models", len(models), list(models)[:15])
            for pat in [r"csg\.json", r"/handlers/[^\s\"']+", r"/api/[^\s\"']+"]:
                hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
                if hits:
                    print("pat", hits[:10])


if __name__ == "__main__":
    main()
