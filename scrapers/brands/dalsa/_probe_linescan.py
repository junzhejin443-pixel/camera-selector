"""Probe Teledyne Model Finder for Line Scan rows (DALSA families)."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "dalsa"
OUT.mkdir(parents=True, exist_ok=True)

CANDIDATE_URLS = [
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/?f4872=Line%20Scan",
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/?f4872=Line%20scan",
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/?f4872=Linescan",
    "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/",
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
        url = CANDIDATE_URLS[0]
        print("[nav]", url, flush=True)
        page.goto(url, wait_until="domcontentloaded", timeout=120000)
        time.sleep(8)

        # dump filter options / page text hints
        info = page.evaluate(
            """() => {
            const labels = [];
            document.querySelectorAll('label, button, a, span, li').forEach(el => {
                const t = (el.innerText||'').trim();
                if (/line\\s*scan|area\\s*scan|扫描|filter|product/i.test(t) && t.length < 80)
                    labels.push(t.slice(0,80));
            });
            // unique
            return [...new Set(labels)].slice(0, 80);
        }"""
        )
        print("[labels]", len(info))
        for t in info[:40]:
            print(" ", t)

        # scroll to load table
        for _ in range(50):
            page.mouse.wheel(0, 4000)
            time.sleep(0.15)
        time.sleep(2)

        raw_rows = page.evaluate(
            """() => {
            const out = [];
            document.querySelectorAll('table tr').forEach(tr => {
                const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                if (cells.length >= 3) out.push(cells);
            });
            // also try role=row
            if (out.length < 5) {
                document.querySelectorAll('[role=row]').forEach(tr => {
                    const cells = [...tr.querySelectorAll('[role=cell],[role=columnheader],th,td')]
                        .map(c => (c.innerText||'').trim());
                    if (cells.length >= 3) out.push(cells);
                });
            }
            return out;
        }"""
        )
        print("[rows]", len(raw_rows))
        (OUT / "linescan_finder_rows.json").write_text(
            json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        if raw_rows:
            print("[header?]", raw_rows[0])
            print("[sample1]", raw_rows[1] if len(raw_rows) > 1 else None)
            print("[sample2]", raw_rows[2] if len(raw_rows) > 2 else None)

        # product line counts from first column
        lines = Counter()
        for cells in raw_rows[:500]:
            if not cells:
                continue
            first = (cells[0] or "").split("\n")[0].strip()
            if first and len(first) < 80:
                lines[first] += 1
        print("[product lines top]")
        for k, v in lines.most_common(30):
            print(f"  {v:4d} {k}")

        # Linea / Piranha hits
        hits = Counter()
        for cells in raw_rows:
            blob = " ".join(cells)
            for name in (
                "Linea",
                "Piranha",
                "AxCIS",
                "Genie",
                "Falcon",
                "Blackfly",
                "Oryx",
                "Contact Image",
                "TDI",
            ):
                if re.search(name, blob, re.I):
                    hits[name] += 1
        print("[family hits]", dict(hits))

        # try alternate URL if empty
        if len(raw_rows) < 5:
            for alt in CANDIDATE_URLS[1:]:
                print("[try]", alt, flush=True)
                page.goto(alt, wait_until="domcontentloaded", timeout=120000)
                time.sleep(6)
                # click Line Scan filter if present
                try:
                    loc = page.get_by_text(re.compile(r"Line\s*Scan", re.I)).first
                    if loc.count() if hasattr(loc, "count") else True:
                        loc.click(timeout=3000)
                        time.sleep(4)
                except Exception as e:
                    print("  click fail", e)
                for _ in range(40):
                    page.mouse.wheel(0, 4000)
                    time.sleep(0.12)
                raw2 = page.evaluate(
                    """() => {
                    const out = [];
                    document.querySelectorAll('table tr').forEach(tr => {
                        const cells = [...tr.querySelectorAll('th,td')].map(c => (c.innerText||'').trim());
                        if (cells.length >= 3) out.push(cells);
                    });
                    return out;
                }"""
                )
                print("  rows", len(raw2))
                if len(raw2) > len(raw_rows):
                    raw_rows = raw2
                    (OUT / "linescan_finder_rows.json").write_text(
                        json.dumps(raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    break

        page.screenshot(path=str(OUT / "linescan_finder.png"), full_page=False)
        html = page.content()
        (OUT / "linescan_finder.html").write_text(html[:500000], encoding="utf-8", errors="replace")
        browser.close()
        print("[done] rows=", len(raw_rows))


if __name__ == "__main__":
    main()
