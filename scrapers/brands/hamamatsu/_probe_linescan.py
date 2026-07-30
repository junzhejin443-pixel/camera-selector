"""Probe Hamamatsu Photonics line-scan / TDI camera pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
OUT.mkdir(parents=True, exist_ok=True)

BASES = [
    "https://www.hamamatsu.com",
    "https://www.hamamatsu.com.cn",
    "https://camera.hamamatsu.com",
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
    }
)

SEEDS = [
    "https://www.hamamatsu.com/eu/en/product/cameras.html",
    "https://www.hamamatsu.com/jp/en/product/cameras.html",
    "https://www.hamamatsu.com/us/en/product/cameras.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/line-scan-cameras.html",
    "https://www.hamamatsu.com/eu/en/product/optical-sensors/image-sensor/cmos-linear-image-sensors.html",
    "https://www.hamamatsu.com/eu/en/product/optical-sensors/image-sensor/tdi-cmos-image-sensors.html",
    "https://camera.hamamatsu.com/jp/en/product_selection_guide/line_scan.html",
    "https://www.hamamatsu.com.cn/zh-cn/product/cameras.html",
    "https://www.hamamatsu.com/eu/en/search.html?q=line+scan+camera",
]


def main() -> None:
    for url in SEEDS:
        try:
            r = S.get(url, timeout=50, allow_redirects=True)
            print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:110]}")
            if r.status_code != 200:
                continue
            safe = re.sub(r"[^\w\-]+", "_", url)[-70:]
            (OUT / f"page_{safe}.html").write_text(
                r.text[:500000], encoding="utf-8", errors="replace"
            )
            soup = BeautifulSoup(r.text, "html.parser")
            print("  title", (soup.title.get_text(strip=True) if soup.title else "")[:90])
            for a in soup.find_all("a", href=True):
                t = a.get_text(" ", strip=True)
                h = urljoin(r.url, a["href"])
                if re.search(
                    r"line.?scan|TDI|linear|线扫|线阵|C1395|C1444|C1544|C1574|ORCA|camera",
                    t + h,
                    re.I,
                ) and len(t) < 70:
                    print(f"  [{t[:50]}] {h[:120]}")
        except Exception as e:
            print("FAIL", url, e)

    # try product search API patterns
    for path in [
        "/eu/en/search/product.json?q=line+scan",
        "/eu/en/api/search?q=line+scan+camera",
    ]:
        url = "https://www.hamamatsu.com" + path
        try:
            r = S.get(url, timeout=30)
            print("API", path, r.status_code, len(r.content), r.headers.get("content-type", "")[:40])
            if r.status_code == 200 and r.text[:1] in "{[":
                (OUT / "search_api.json").write_text(r.text[:100000], encoding="utf-8")
        except Exception as e:
            print("API fail", e)


if __name__ == "__main__":
    main()
