"""Playwright: dump Model Finder rows for DALSA Genie/Falcon etc."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "dalsa_probe"
OUT.mkdir(parents=True, exist_ok=True)
URL = "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/?f4872=Area%20Scan"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
        )
        print("[nav]", URL)
        page.goto(URL, wait_until="domcontentloaded", timeout=120000)
        time.sleep(6)
        for _ in range(40):
            page.mouse.wheel(0, 4000)
            time.sleep(0.2)
        time.sleep(3)

        raw = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 4) out.push(cells);
            });
            return out;
        }"""
        )
        (OUT / "area_scan_rows.json").write_text(
            json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("rows", len(raw))
        if raw:
            print("header?", raw[0])
            print("row1", raw[1] if len(raw) > 1 else None)

        dalsa_re = re.compile(
            r"Genie|Falcon|Calibir|Nano|\bFA-|\bG2-|\bG3-|\bG5-|\bBOA|"
            r"Piranha|Linea|Xtium|DALSA",
            re.I,
        )
        hits = [r for r in raw if dalsa_re.search(" ".join(r))]
        print("dalsa-like", len(hits))
        # series prefixes
        models = []
        for r in hits:
            text = r[0]
            # last line often model
            parts = [p.strip() for p in text.split("\n") if p.strip()]
            models.append(parts[-1] if parts else text)
            if len(models) <= 8:
                print(" sample", parts)
        print("line prefixes", Counter((m.split("-")[0] if m else "") for m in models).most_common(20))
        # product line first line
        print(
            "product lines",
            Counter((r[0].split("\n")[0].strip() if r else "") for r in hits).most_common(20),
        )

        # links
        links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        dlinks = [h for h in links if re.search(r"genie|falcon|calibir|model=", h, re.I)]
        print("dalsa links", len(dlinks))
        for h in dlinks[:15]:
            print(" ", h[:120])
        browser.close()


if __name__ == "__main__":
    main()
