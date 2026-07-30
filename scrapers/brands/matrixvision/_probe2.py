"""Deep probe Balluff assets docs + archive for Matrix Vision camera models."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "matrixvision"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 Chrome/122"


def get(url: str):
    try:
        r = S.get(url, timeout=55, allow_redirects=True)
        print(f"GET {r.status_code:3d} {len(r.content):7d} {url[:100]}")
        return r if r.status_code == 200 else None
    except Exception as e:
        print("FAIL", url, e)
        return None


def main() -> None:
    # crawl documentation index trees
    seeds = [
        "https://assets.balluff.com/documents/DRF_957327_AA_000/index.html",
        "https://assets.balluff.com/documents/DRF_957345_AA_000/index.html",
        "https://assets.balluff.com/documents/DRF_957345_AA_000/mvBC_page_introduction.html",
        "https://assets.balluff.com/documents/DRF_959442_AA_000/index.html",
        "https://assets.balluff.com/documents/DRF_957327_AA_000/Technical_data_page.html",
        "https://assets.balluff.com/documents/DRF_957345_AA_000/Technical_data_page.html",
        "https://assets.balluff.com/documents/DRF_957345_AA_000/Available_sensors_page.html",
        "https://assets.balluff.com/documents/DRF_957327_AA_000/Available_sensors_page.html",
        "https://assets.balluff.com/documents/DRF_959442_AA_000/Available_sensors_page.html",
        "https://assets.balluff.com/documents/DRF_957327_AA_000/Sensors_page.html",
        "https://assets.balluff.com/documents/DRF_957345_AA_000/Sensors_page.html",
        "https://web.archive.org/web/20220601000000/https://www.matrix-vision.com/USB3-vision-camera-mvbluefox3.html",
        "https://web.archive.org/web/20220601000000/https://www.matrix-vision.com/GigE-Vision-camera-mvbluecougar-x.html",
        "https://web.archive.org/web/20220101000000/https://www.matrix-vision.com/Dual-GigE-Vision-camera-mvbluecougar-xd.html",
        "https://web.archive.org/web/20220101000000/https://www.matrix-vision.com/USB2.0-industrial-camera-mvbluefox.html",
        "https://web.archive.org/web/20220101000000/https://www.matrix-vision.com/single-board-camera-mvbluefox-mlc.html",
    ]
    all_links: set[str] = set()
    for u in seeds:
        r = get(u)
        if not r:
            continue
        safe = re.sub(r"[^\w\-]+", "_", u)[-55:]
        (OUT / f"doc_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
        soup = BeautifulSoup(r.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:80])
        print(" tables", len(soup.find_all("table")))
        for ti, t in enumerate(soup.find_all("table")[:3]):
            for tr in t.find_all("tr")[:10]:
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if any(cells):
                    print("  T", cells[:10])
        for a in soup.find_all("a", href=True):
            full = urljoin(r.url, a["href"])
            if "assets.balluff.com" in full or "matrix-vision" in full:
                all_links.add(full.split("#")[0])
                t = a.get_text(" ", strip=True)
                if re.search(r"sensor|model|technical|available|Blue|BVS|mv", t + full, re.I):
                    if len(t) < 50:
                        print("  a", t[:40], "->", full[:100])

        models = re.findall(
            r"\b(?:mvBlueFOX3|mvBlueCOUGAR|mvBlueFOX|BVS\s*CA[-A-Z0-9]+|mvBF3|mvBC)[-A-Za-z0-9]*",
            r.text,
            re.I,
        )
        print(" models sample", sorted(set(models))[:25])

    # try common sensor list paths under docs
    for base in [
        "https://assets.balluff.com/documents/DRF_957345_AA_000/",
        "https://assets.balluff.com/documents/DRF_957327_AA_000/",
        "https://assets.balluff.com/documents/DRF_959442_AA_000/",
    ]:
        for name in [
            "Available_sensors_page.html",
            "Sensors_page.html",
            "Sensor_list_page.html",
            "Technical_data_page.html",
            "Models_page.html",
            "Order_code_page.html",
            "Order_codes_page.html",
            "toc.html",
            "index.html",
        ]:
            u = base + name
            if u in seeds:
                continue
            r = get(u)
            if not r or len(r.content) < 500:
                continue
            safe = re.sub(r"[^\w\-]+", "_", u)[-55:]
            (OUT / f"doc_{safe}.html").write_text(r.text, encoding="utf-8", errors="replace")
            soup = BeautifulSoup(r.text, "html.parser")
            print("OK", name, "tables", len(soup.find_all("table")), "title", (soup.title.get_text(strip=True) if soup.title else "")[:50])
            for ti, t in enumerate(soup.find_all("table")[:2]):
                for tr in t.find_all("tr")[:8]:
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if any(cells):
                        print("  ", cells[:8])


if __name__ == "__main__":
    main()
