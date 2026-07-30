"""Probe Brigates line-scan category & product detail pages."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "brigates"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.brigates.com"

CATS = [
    ("tdi_sensor", f"{BASE}/products/chaogaozhenlutuxiangchuanganqi/"),
    ("xray_line_sensor", f"{BASE}/products/xguangxianzhenchuanganqi/"),
    ("xray_line_module", f"{BASE}/products/xshexianxianzhentanceqi/"),
    ("tdi_camera", f"{BASE}/products/gaosutdixianzhenxiangji/"),
]


def dump_page(page, url: str, tag: str) -> str:
    print("\n====", tag, url)
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    html = page.content()
    safe = re.sub(r"[^\w\-]+", "_", tag)[:40]
    (RAW / f"cat_{safe}.html").write_text(html, encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    print("title", page.title(), "len", len(html))

    # product cards / detail links
    details = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True)
        if re.search(r"/\d+\.html", href) or re.search(r"products/.+/\d+", href):
            details.append((href, text[:100]))
    # dedupe
    seen = set()
    uniq = []
    for h, t in details:
        if h not in seen:
            seen.add(h)
            uniq.append((h, t))
    print("detail candidates", len(uniq))
    for h, t in uniq[:40]:
        print(" ", h, "|", t)

    # tables
    for ti, table in enumerate(soup.find_all("table")[:3]):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        print(f"table{ti} rows={len(rows)}")
        for row in rows[:12]:
            print(" ", row[:8])

    # list items with specs
    text = soup.get_text("\n", strip=True)
    for line in text.splitlines():
        if re.search(r"kHz|行频|分辨率|像元|pixel|TDI|线阵", line, re.I) and 3 < len(line) < 100:
            print("spec-line:", line)
    return html


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="zh-CN",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()
        first_detail = None
        for tag, url in CATS:
            dump_page(page, url, tag)
            # grab first product link for detail probe
            soup = BeautifulSoup((RAW / f"cat_{tag}.html").read_text(encoding="utf-8"), "html.parser")
            for a in soup.find_all("a", href=True):
                if re.search(r"/\d+\.html", a["href"]):
                    first_detail = a["href"]
                    break

        if first_detail:
            if first_detail.startswith("/"):
                first_detail = BASE + first_detail
            print("\n==== DETAIL", first_detail)
            page.goto(first_detail, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            html = page.content()
            (RAW / "detail_sample.html").write_text(html, encoding="utf-8", errors="replace")
            soup = BeautifulSoup(html, "html.parser")
            print("title", page.title())
            # kv pairs
            for table in soup.find_all("table")[:5]:
                for tr in table.find_all("tr"):
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if len(cells) >= 2:
                        print(" ", cells[0][:40], "=>", cells[1][:80])
            # dl / li
            for li in soup.select("li, .param, .specs, .attribute, tr")[:40]:
                t = li.get_text(" | ", strip=True)
                if re.search(r"分辨率|行频|像元|接口|pixel|kHz|TDI", t, re.I) and len(t) < 150:
                    print("li:", t)
        browser.close()


if __name__ == "__main__":
    main()
