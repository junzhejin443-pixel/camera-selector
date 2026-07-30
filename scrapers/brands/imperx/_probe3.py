"""Parse Imperx selector HTML + count CMOS/CCD table rows."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "imperx_probe"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0"})


def parse_camera_tables(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 3:
            continue
        hdr = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
        if not any("model" in h for h in hdr):
            continue
        if not any("resolution" in h or "megapixel" in h for h in hdr):
            continue
        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not cells or not cells[0]:
                continue
            # skip header repeats
            if cells[0].lower() == "model":
                continue
            out.append(cells)
    return out


def main() -> None:
    html = Path(OUT / "selector.html").read_text(encoding="utf-8", errors="ignore")
    # find largest script
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S | re.I)
    print("scripts", len(scripts), [len(s) for s in scripts])
    big = max(scripts, key=len) if scripts else ""
    (OUT / "selector_big.js").write_text(big, encoding="utf-8", errors="ignore")
    print("big script sample", big[:500].replace("\n", " "))
    for pat in [
        r"https?://[^\"']+\.json",
        r"/wp-content/[^\"']+",
        r"camera[s]?\s*[:=]",
        r"\.getJSON\([^)]+\)",
        r"ajax\([^)]{0,200}\)",
        r"fetch\([^)]{0,200}\)",
    ]:
        hits = list(dict.fromkeys(re.findall(pat, big, re.I)))
        if hits:
            print(pat, hits[:15])

    for path, label in [
        ("https://www.imperx.com/cmos-cameras/", "cmos"),
        ("https://www.imperx.com/ccd-cameras/", "ccd"),
        ("https://www.imperx.com/ip67-cameras/", "ip67"),
        ("https://www.imperx.com/swir/", "swir"),
    ]:
        r = S.get(path, timeout=50)
        rows = parse_camera_tables(r.text)
        print(f"\n{label} table rows={len(rows)}")
        if rows:
            print(" sample", rows[0][:10])
            print(" sample2", rows[1][:10] if len(rows) > 1 else None)
            # unique models
            models = [r[0] for r in rows]
            print(" unique models", len(set(models)))
            # interfaces
            # find interface col - usually last-ish
            print(" interfaces", Counter(r[8] if len(r) > 8 else r[-1] for r in rows).most_common(12))
            # spectrum
            if len(rows[0]) > 7:
                print(" spectrum", Counter(r[7] for r in rows).most_common(8))


if __name__ == "__main__":
    main()
