"""Probe 汇川视觉 (Inovance Vision) product site."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "inovance"
OUT.mkdir(parents=True, exist_ok=True)
BASES = [
    "http://www.inovance-iv.cn",
    "https://www.inovance-iv.cn",
    "https://www.inovance.com",
]
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)


def get(url: str, timeout: int = 45) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        print(f"GET {r.status_code} {len(r.content):7d} {r.url[:120]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print(f"FAIL {url}: {e}")
        return None


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="replace")


def main() -> None:
    urls = [
        "http://www.inovance-iv.cn/",
        "https://www.inovance-iv.cn/",
        "http://www.inovance-iv.cn/product.html",
        "http://www.inovance-iv.cn/products.html",
        "http://www.inovance-iv.cn/product/",
        "http://www.inovance-iv.cn/camera.html",
        "http://www.inovance-iv.cn/about.html",
        "https://www.inovance.com/",
        "https://www.inovance.com/hc/product",
    ]
    for u in urls:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:80]
        save(f"page_{safe}.html", r.text[:500000])
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        # nav links
        for a in soup.find_all("a", href=True)[:80]:
            t = a.get_text(" ", strip=True)
            if any(k in t for k in ("相机", "面阵", "线扫", "产品", "视觉", "camera", "Camera")):
                print("  ", t[:40], "->", urljoin(r.url, a["href"]))

    # try common product paths on inovance-iv
    base = "http://www.inovance-iv.cn"
    for path in [
        "/product/camera.html",
        "/product/area.html",
        "/product/gige.html",
        "/products/camera/",
        "/list.html",
        "/product_list.html",
        "/html/product.html",
        "/index.php/product",
        "/api/product/list",
        "/sitemap.xml",
    ]:
        r = get(base + path)
        if r and len(r.content) > 500:
            save(f"try_{path.strip('/').replace('/', '_') or 'root'}.html", r.text[:300000])


if __name__ == "__main__":
    main()
