"""Discover all Imaging Source series + parse table counts."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "imagingsource"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.theimagingsource.com"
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

LOCALE = "en-us"
MODEL_RE = re.compile(r"\b(D[FM]K|DMM|DFM|D[FM]C|BG[KE]|DZK|DYK)\s*[A-Z0-9][A-Z0-9\-]{2,}", re.I)


def get(url: str) -> str | None:
    try:
        r = SESSION.get(url, timeout=50, allow_redirects=True)
        print(f"{r.status_code} {len(r.content):6d} {r.url}")
        if r.status_code != 200:
            return None
        # skip discontinued redirect dump if path changed away from product
        if "/discontinued" in r.url and "/product/" not in r.url:
            print("  -> discontinued redirect, skip content parse")
            return None
        return r.text
    except Exception as e:
        print("fail", url, e)
        return None


def extract_series_urls(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    found: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        full = urljoin(base_url, href)
        # series pages: /product/industrial/33g/  (not product leaf)
        m = re.search(
            r"/(en-[a-z]{2})/product/(industrial|board|unique|oem)/([^/?#]+)/?$",
            full,
            re.I,
        )
        if m:
            # normalize to en-us
            full = re.sub(r"/en-[a-z]{2}/", f"/{LOCALE}/", full, count=1)
            if not full.endswith("/"):
                full += "/"
            found.add(full)
    return sorted(found)


def parse_product_table(html: str, series_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            # also get link from product code cell
            link = None
            for a in tr.find_all("a", href=True):
                if re.search(r"/product/(industrial|board)/", a["href"], re.I):
                    link = urljoin(series_url, a["href"])
                    break
            if any(cells):
                rows.append((cells, link))
        if len(rows) < 2:
            continue
        header = [h.lower() for h in rows[0][0]]
        # find product code col
        idx_code = None
        for i, h in enumerate(header):
            if "product" in h and "code" in h or h in {"product code", "model", "camera"}:
                idx_code = i
                break
        if idx_code is None:
            # first non-empty header with DMK-like later
            for i, h in enumerate(header):
                if "product" in h or "code" in h:
                    idx_code = i
                    break
        if idx_code is None:
            continue

        def col(*names: str) -> int | None:
            for i, h in enumerate(header):
                for n in names:
                    if n in h:
                        return i
            return None

        i_mp = col("mp")
        i_res = col("resolution")
        i_fps = col("fps")
        i_fmt = col("format")
        i_sensor = col("sensor")
        i_mc = col("mono", "color")
        i_shut = col("shutter")
        i_pix = col("pixel")

        for cells, link in rows[1:]:
            if idx_code >= len(cells):
                continue
            code = cells[idx_code].strip()
            if not code or not MODEL_RE.search(code.replace(" ", "")):
                # try any cell
                code2 = None
                for c in cells:
                    if MODEL_RE.search(c.replace(" ", "")):
                        code2 = c
                        break
                if not code2:
                    continue
                code = code2
            def g(i: int | None) -> str | None:
                if i is None or i >= len(cells):
                    return None
                v = cells[i].strip().replace("\u200b", "")
                return v or None

            out.append(
                {
                    "model": code,
                    "mp": g(i_mp),
                    "res": g(i_res),
                    "fps": g(i_fps),
                    "format": g(i_fmt),
                    "sensor": g(i_sensor),
                    "color": g(i_mc),
                    "shutter": g(i_shut),
                    "pixel": g(i_pix),
                    "url": link,
                    "series_url": series_url,
                }
            )
        if out:
            break
    return out


def main() -> None:
    industrial = f"{BASE}/{LOCALE}/product/industrial/"
    board = f"{BASE}/{LOCALE}/product/board/"
    unique = f"{BASE}/{LOCALE}/product/unique/"
    finder = f"{BASE}/{LOCALE}/product/camerafinder/"

    all_series: set[str] = set()
    for landing in [industrial, board, unique, finder]:
        html = get(landing)
        if not html:
            continue
        name = landing.rstrip("/").split("/")[-1]
        (OUT / f"landing_{name}.html").write_text(html, encoding="utf-8", errors="replace")
        for u in extract_series_urls(html, landing):
            all_series.add(u)

    # also industrial page body may list series without trailing pattern — scan anchors
    print("\nseries discovered", len(all_series))
    for u in sorted(all_series):
        print(" ", u)

    all_rows = []
    for u in sorted(all_series):
        html = get(u)
        if not html:
            continue
        slug = u.rstrip("/").split("/")[-1]
        cat = u.rstrip("/").split("/")[-2]
        (OUT / f"series_{cat}_{slug}.html").write_text(html, encoding="utf-8", errors="replace")
        rows = parse_product_table(html, u)
        print(f"  table rows={len(rows)}  {slug}")
        for r in rows:
            r["category"] = cat
            r["series"] = slug
        all_rows.extend(rows)

    print("\nTOTAL rows", len(all_rows))
    print("by series", Counter(r["series"] for r in all_rows).most_common())
    print("by cat", Counter(r["category"] for r in all_rows).most_common())
    print("sample", all_rows[:3])

    # camera finder tables?
    html = get(finder)
    if html:
        soup = BeautifulSoup(html, "html.parser")
        print("finder tables", len(soup.find_all("table")))
        for t in soup.find_all("table")[:1]:
            n = len(t.find_all("tr"))
            print("  first table rows", n)


if __name__ == "__main__":
    main()
