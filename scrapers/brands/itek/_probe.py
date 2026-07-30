"""Probe 埃科光电 I-TEK (i-tek.cn) for area-scan camera data."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "itek_probe"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
)

URLS = [
    "https://www.i-tek.cn/",
    "https://i-tek.cn/",
    "https://www.i-tek.cn/Product/Camera/AreaScanCameras",
    "https://i-tek.cn/Product/Camera/AreaScanCameras",
    "https://www.i-tek.cn/Product",
    "https://www.i-tek.cn/api/product",
    "https://www.i-tek.cn/api/products",
]


def save(name: str, text: str | bytes) -> None:
    path = OUT / name
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8", errors="ignore")


def main() -> None:
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40, allow_redirects=True)
        except Exception as e:
            print("ERR", e)
            continue
        print("status", r.status_code, "len", len(r.content), "final", r.url[:100])
        print("ct", (r.headers.get("content-type") or "")[:50])
        slug = re.sub(r"[^\w]+", "_", u)[-60:]
        body = r.content
        if "json" in (r.headers.get("content-type") or "") or body[:1] in (b"{", b"["):
            save(f"{slug}.json", body)
            try:
                data = r.json()
                print("json", type(data).__name__, str(data)[:300])
            except Exception as e:
                print("json fail", e)
        else:
            text = r.text
            save(f"{slug}.html", text)
            soup = BeautifulSoup(text, "html.parser")
            print("title", (soup.title.string if soup.title else "")[:80])
            # scripts / apis
            for sc in soup.find_all("script", src=True):
                src = sc["src"]
                if any(k in src.lower() for k in ("app", "main", "chunk", "product", "api")):
                    print(" script", src[:140])
            for pat in [
                r"/api/[^\s\"']+",
                r"[^\s\"']+\.json",
                r"/Product/[^\s\"']+",
                r"AreaScan[^\s\"']*",
            ]:
                hits = list(dict.fromkeys(re.findall(pat, text, re.I)))
                if hits:
                    print("pat", pat[:30], hits[:12])
            links = []
            for a in soup.find_all("a", href=True):
                href = a["href"]
                t = a.get_text(" ", strip=True)
                if re.search(r"面阵|Area|Camera|产品|UA|UL|系列", href + t, re.I):
                    links.append((t[:40], href[:120]))
            print("links", len(links))
            for t, h in links[:20]:
                print(" ", t, "->", h)

    # try common SPA / cms endpoints
    extra = [
        "https://www.i-tek.cn/Product/Camera",
        "https://www.i-tek.cn/Product/list",
        "https://www.i-tek.cn/api/Product/GetList",
        "https://www.i-tek.cn/api/Product/GetProductList",
        "https://www.i-tek.cn/api/product/list",
        "https://www.i-tek.cn/api/WebProduct/GetList",
        "https://www.i-tek.cn/en/Product/Camera/AreaScanCameras",
        "https://www.i-tek.cn/Product/Camera/AreaScanCameras?page=1",
    ]
    print("\n=== extras")
    for u in extra:
        try:
            r = S.get(u, timeout=25)
            print(r.status_code, len(r.content), (r.headers.get("content-type") or "")[:30], u[:90])
            if r.status_code == 200 and len(r.content) > 100:
                name = "ex_" + re.sub(r"[^\w]+", "_", u)[-50:]
                if r.content[:1] in (b"{", b"["):
                    save(name + ".json", r.content)
                else:
                    save(name + ".html", r.text[:300000])
        except Exception as e:
            print("ERR", e, u)


if __name__ == "__main__":
    main()
