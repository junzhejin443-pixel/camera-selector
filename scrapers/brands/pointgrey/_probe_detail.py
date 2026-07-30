import re
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pointgrey_probe"
OUT.mkdir(parents=True, exist_ok=True)

urls = [
    "https://www.teledynevisionsolutions.com/products/blackfly-s-usb3/?model=BFS-U3-51S5M-C&vertical=machine%20vision&segment=iis",
    "https://www.teledynevisionsolutions.com/products/blackfly-s-gige/?model=BFS-PGE-50S5M-C&vertical=machine%20vision&segment=iis",
    "https://www.teledynevisionsolutions.com/products/blackfly-s-board-level/?model=BFS-U3-50S5M-BD2&vertical=machine%20vision&segment=iis",
]

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
    )

    def on_resp(resp):
        u = resp.url
        if resp.status != 200:
            return
        if any(x in u.lower() for x in ["api", "json", "product", "model", "graphql"]):
            try:
                t = resp.text()
            except Exception:
                return
            if len(t) < 100:
                return
            if any(
                k in t.lower()
                for k in ["imx", "resolution", "sensor", "bfs-", "shutter", "pixel"]
            ):
                safe = re.sub(r"[^\w.-]+", "_", u)[:120]
                (OUT / f"d_{safe}.json").write_text(t[:2000000], encoding="utf-8")
                print("HIT", u[:180], len(t), flush=True)

    page.on("response", on_resp)
    for u in urls:
        print("GOTO", u, flush=True)
        page.goto(u, wait_until="domcontentloaded", timeout=90000)
        time.sleep(5)
        text = page.inner_text("body")
        (OUT / "detail_body.txt").write_text(text[:15000], encoding="utf-8")
        for key in [
            "Sensor",
            "Resolution",
            "IMX",
            "Global",
            "Shutter",
            "Pixel",
            "2448",
            "Frame Rate",
        ]:
            if key.lower() in text.lower():
                print(" has", key, flush=True)
        # print lines with sensor/res
        for line in text.splitlines():
            if re.search(r"sensor|resolution|imx|shutter|pixel size|frame rate", line, re.I):
                if len(line.strip()) < 200:
                    print(" L:", line.strip()[:180], flush=True)
        # specs table
        rows = page.evaluate(
            """() => [...document.querySelectorAll('table tr')].map(tr =>
              [...tr.querySelectorAll('th,td')].map(c => c.innerText.trim())
            ).filter(r => r.length>=2).slice(0,40)"""
        )
        print("table rows", len(rows), flush=True)
        for r in rows[:25]:
            print(" T", r, flush=True)
    browser.close()
