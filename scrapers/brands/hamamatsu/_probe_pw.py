"""Playwright probe Hamamatsu TDI product lineup."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "hamamatsu"
OUT.mkdir(parents=True, exist_ok=True)

URLS = [
    "https://www.hamamatsu.com/eu/en/product/cameras/tdi-cameras.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/board-level-tdi-cameras.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-line-scan-cameras/x-ray-line-scan-cameras.html",
    "https://www.hamamatsu.com/eu/en/product/cameras/x-ray-tdi-cameras.html",
    "https://camera.hamamatsu.com/all/en/index.html",
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        for url in URLS:
            print("===", url, flush=True)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=120000)
            except Exception as e:
                print("  goto fail", e)
                continue
            time.sleep(6)
            for _ in range(20):
                page.mouse.wheel(0, 3000)
                time.sleep(0.15)
            time.sleep(2)
            html = page.content()
            safe = re.sub(r"[^\w\-]+", "_", url)[-60:]
            (OUT / f"pw_{safe}.html").write_text(
                html[:800000], encoding="utf-8", errors="replace"
            )
            # model codes Cxxxx
            codes = sorted(set(re.findall(r"\bC\d{4}[A-Z0-9\-]*\b", html)))
            print("  C-codes", len(codes), codes[:20])
            # links containing product
            links = page.eval_on_selector_all(
                "a[href]",
                """els => els.map(e => ({t:(e.innerText||'').trim().slice(0,80), h:e.href}))
                   .filter(x => /tdi|line|C\\d{4}|camera|product/i.test(x.t+x.h) && x.t.length<80)""",
            )
            seen = set()
            for L in links:
                key = L["h"].split("?")[0]
                if key in seen:
                    continue
                seen.add(key)
                if re.search(r"C\d{4}|/product/cameras/.+\.html", L["h"], re.I):
                    if L["h"].count("/") > 6 or re.search(r"C\d{4}", L["t"] + L["h"]):
                        print(f"  [{L['t'][:50]}] {L['h'][:120]}")
            # tables
            rows = page.evaluate(
                """() => {
                const out=[];
                document.querySelectorAll('table tr').forEach(tr=>{
                  const cells=[...tr.querySelectorAll('th,td')].map(c=>(c.innerText||'').trim());
                  if(cells.length>=2) out.push(cells);
                });
                return out.slice(0,40);
            }"""
            )
            print("  table rows", len(rows))
            for r in rows[:8]:
                print("   ", r[:6])
            # JSON-LD
            ld = page.evaluate(
                """() => [...document.querySelectorAll('script[type*=ld+json]')].map(s=>s.textContent).slice(0,5)"""
            )
            for i, t in enumerate(ld or []):
                if t and ("Product" in t or "C1" in t):
                    print("  ld+json", i, t[:200].replace("\n", " "))
                    (OUT / f"ld_{safe}_{i}.json").write_text(t, encoding="utf-8")
        browser.close()


if __name__ == "__main__":
    main()
