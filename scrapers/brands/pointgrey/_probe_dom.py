import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pointgrey_probe"
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    )
    page.goto(
        "https://www.teledynevisionsolutions.com/categories/cameras/modelselector/",
        wait_until="domcontentloaded",
        timeout=90000,
    )
    time.sleep(6)

    # try click Teledyne FLIR brand filter
    for sel in [
        "text=Teledyne FLIR",
        "label:has-text('Teledyne FLIR')",
        "text=FLIR",
        "text=Area Scan",
    ]:
        try:
            page.locator(sel).first.click(timeout=2500)
            time.sleep(1.5)
            print("clicked", sel)
        except Exception as e:
            print("no", sel, type(e).__name__)

    time.sleep(2)
    # scroll to load
    for _ in range(15):
        page.mouse.wheel(0, 2500)
        time.sleep(0.3)

    # extract table-like content
    data = page.evaluate(
        """() => {
        const rows = [];
        // try tables
        document.querySelectorAll('table tr').forEach(tr => {
            const cells = [...tr.querySelectorAll('th,td')].map(c => c.innerText.trim());
            if (cells.length >= 3) rows.push({type:'table', cells});
        });
        // model links
        document.querySelectorAll('a[href*="model="]').forEach(a => {
            rows.push({type:'link', text:a.innerText.trim(), href:a.href});
        });
        // any element with BFS-
        document.querySelectorAll('body *').forEach(el => {
            if (el.children.length===0 && /BFS-|BFLY-|GS3-|ORX-|FFY-/.test(el.innerText||'')) {
                rows.push({type:'text', text:(el.innerText||'').trim().slice(0,200)});
            }
        });
        return rows.slice(0, 500);
    }"""
    )
    (OUT / "dom_extract.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("extracted", len(data))
    for r in data[:30]:
        print(r)

    # also dump all BFS model query params
    links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    models = sorted(
        set(
            re.findall(r"model=([A-Z0-9\-]+)", " ".join(links), re.I)
            + re.findall(r"(BFS-[A-Z0-9\-]+)", " ".join(links), re.I)
        )
    )
    print("models from links", len(models))
    (OUT / "models_from_links.json").write_text(
        json.dumps(models, indent=2), encoding="utf-8"
    )
    for m in models[:40]:
        print(m)

    browser.close()
