"""Probe 凌云光 LUSTER industrial camera pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "luster"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.lusterinc.com"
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


def get(url: str) -> requests.Response | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {r.url[:120]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    seeds = [
        f"{BASE}/",
        f"{BASE}/product/",
        f"{BASE}/visual-device-category/",
        f"{BASE}/tool/",
        f"{BASE}/visual-device-category/smart-camera/",
        "https://www.lusterinc.com/visual-device-category/lbas%E8%87%AA%E4%B8%BB%E9%9D%A2%E9%98%B5%E5%B7%A5%E4%B8%9A%E7%9B%B8%E6%9C%BA-usb%E6%8E%A5%E5%8F%A3/",
        f"{BASE}/visual-device-category/industrial_camera/",
    ]
    links: set[str] = set()
    for u in seeds:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[:70]
        (OUT / f"page_{safe}.html").write_text(r.text[:500000], encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"]).split("#")[0]
            t = a.get_text(" ", strip=True)
            if re.search(
                r"相机|面阵|线阵|camera|lbas|product|visual|gige|usb|cxp|系列|选型",
                t + full,
                re.I,
            ):
                if len(t) < 55:
                    print("  ", t[:45], "->", full[:110])
                links.add(full.split("?")[0])

    # try common category paths
    cats = [
        f"{BASE}/visual-device-category/area-scan/",
        f"{BASE}/visual-device-category/area_camera/",
        f"{BASE}/visual-device-category/area-camera/",
        f"{BASE}/product-category/area-scan-camera/",
        f"{BASE}/products/camera/",
    ]
    for u in cats:
        r = get(u)
        if r:
            soup = BeautifulSoup(r.text, "html.parser")
            print("CAT", u, "title", (soup.title.get_text(strip=True) if soup.title else "")[:50])
            for a in soup.find_all("a", href=True):
                full = urljoin(r.url, a["href"]).split("?")[0]
                if re.search(r"product|lbas|camera|面阵", full, re.I):
                    links.add(full)

    cleaned = sorted(links)
    print("LINKS", len(cleaned))
    (OUT / "links.json").write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
