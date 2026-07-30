"""Parse csg.json and discover filter params / quick-view."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "jai_probe"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json, text/html,*/*"})


def main() -> None:
    data = json.loads((OUT / "https_www_jai_com_handlers_csg_json.json").read_text(encoding="utf-8"))
    print("amount", data.get("amountOfResults"))
    html = data.get("products") or ""
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.find_all("tr")
    print("rows", len(rows))
    hdr = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
    print("hdr", hdr)

    items = []
    for tr in rows[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
        a = tr.find("a")
        if not a:
            continue
        items.append(
            {
                "model": a.get_text(" ", strip=True),
                "href": a.get("href"),
                "cells": cells,
            }
        )
    print("items", len(items))
    print("sample", items[0])
    print("sample2", items[1])
    print(
        "series",
        Counter(
            (re.match(r"([A-Za-z]+)", m["model"]) or [None, "?"])[1].upper()
            for m in items
        ).most_common(15),
    )

    # filter filter names
    filters = data.get("filters") or []
    names = Counter(f.get("name") for f in filters)
    print("filter names", names.most_common(30))
    # active filters sample
    active = [f for f in filters if f.get("isActive") == "true"]
    print("active filters", len(active))
    for f in filters:
        if f.get("name") and "scan" in str(f.get("name")).lower():
            print(" scan-related", f)
        if f.get("name") and "type" in str(f.get("name")).lower() and f.get("value") not in (None, "", "all"):
            if f.get("amountOfResults"):
                print(" type", f.get("name"), f.get("value"), f.get("amountOfResults"), f.get("isActive"))

    # guide page for form
    guide = (OUT / "https_www_jai_com_products_camera_selection_guide_.html").read_text(
        encoding="utf-8", errors="ignore"
    )
    for pat in [
        r"prod[A-Za-z]+",
        r"name=\"[^\"]+\"",
        r"data-filter[^\"]*",
        r"csg\.json\?[^\"]*",
        r"handlers/csg[^\"]*",
    ]:
        hits = list(dict.fromkeys(re.findall(pat, guide)))
        if "prod" in pat:
            hits = [h for h in hits if "prod" in h.lower()][:40]
        print(pat[:30], hits[:20])

    # try query for area
    for params in [
        {},
        {"prodScanType": "Area"},
        {"prodSensorType": "Area"},
        {"scanType": "area"},
        {"type": "area"},
        {"prodCameraType": "Area Scan"},
    ]:
        r = S.get("https://www.jai.com/handlers/csg.json", params=params, timeout=40)
        try:
            d = r.json()
            print("GET params", params, "amount", d.get("amountOfResults"), "status", d.get("status"))
        except Exception as e:
            print("fail", params, e, r.text[:80])

    # POST?
    r = S.post(
        "https://www.jai.com/handlers/csg.json",
        data={"prodScanType": "Area"},
        timeout=40,
    )
    try:
        print("POST amount", r.json().get("amountOfResults"))
    except Exception:
        print("POST", r.status_code, r.text[:100])

    # quick view
    r = S.get("https://www.jai.com/handlers/csg-quick-view?id=666", timeout=30)
    print("qv", r.status_code, len(r.content), (r.headers.get("content-type") or "")[:40])
    (OUT / "quick_view_666.html").write_text(r.text, encoding="utf-8", errors="ignore")
    print(r.text[:600].replace("\n", " "))

    # product page sample
    r = S.get("https://www.jai.com/products/go-2400m-pge/", timeout=40)
    print("product page", r.status_code, len(r.text))
    (OUT / "product_go2400.html").write_text(r.text, encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(r.text, "html.parser")
    for table in soup.find_all("table")[:4]:
        trs = table.find_all("tr")
        print(" table", len(trs))
        for tr in trs[:8]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            print("  ", cells[:5])


if __name__ == "__main__":
    main()
