"""Probe 锐芯微 Brigates site for line-scan products."""
from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

RAW = Path(__file__).resolve().parents[2] / "storage" / "raw" / "brigates"
RAW.mkdir(parents=True, exist_ok=True)

URLS = [
    "https://www.brigates.com/",
    "https://www.brigates.com/products",
    "https://www.brigates.com/info/about/",
]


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
        for url in URLS:
            print("\n====", url)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3000)
                html = page.content()
                print("final", page.url, "len", len(html), "title", page.title())
                safe = re.sub(r"[^\w\-]+", "_", url.rstrip("/").split("/")[-1] or "home")
                (RAW / f"pw_{safe}.html").write_text(html, encoding="utf-8", errors="replace")
                soup = BeautifulSoup(html, "html.parser")
                links = []
                for a in soup.find_all("a", href=True):
                    t = a.get_text(" ", strip=True)
                    links.append((a["href"], t[:100]))
                print("links", len(links))
                for h, t in links:
                    blob = (h + " " + t).lower()
                    if any(
                        k in blob
                        for k in [
                            "line",
                            "线",
                            "scan",
                            "product",
                            "系列",
                            "cmos",
                            "相机",
                            "传感器",
                            "tdi",
                            "chip",
                            "module",
                        ]
                    ):
                        print(" ", h, "|", t)
                text = soup.get_text("\n", strip=True)
                for kw in ["线阵", "线扫", "Line Scan", "TDI", "相机", "传感器", "CIS"]:
                    if kw.lower() in text.lower() or kw in text:
                        print("kw hit", kw)
                # print nav-ish sections
                for sel in ["nav", ".nav", ".menu", "header", ".header", ".product"]:
                    els = soup.select(sel)
                    if els:
                        print(sel, "count", len(els), "sample", els[0].get_text(" ", strip=True)[:200])
            except Exception as e:
                print("FAIL", e)
        browser.close()


if __name__ == "__main__":
    main()
