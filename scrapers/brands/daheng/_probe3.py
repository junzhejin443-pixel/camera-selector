import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "daheng_probe"
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/120"})

# cameras index
hub = s.get(
    "https://en.daheng-imaging.com/index.php?m=content&c=index&a=lists&catid=2",
    timeout=60,
)
(OUT / "cameras_index.html").write_text(hub.text, encoding="utf-8", errors="ignore")
pro = re.findall(
    r'href="([^"]*a=prolists[^"]*)"[^>]*>([^<]{0,80})',
    hub.text,
    re.I,
)
print("prolists", len(pro))
seen = {}
for href, name in pro:
    if href.startswith("/"):
        href = "https://en.daheng-imaging.com" + href
    elif not href.startswith("http"):
        href = "https://en.daheng-imaging.com/" + href.lstrip("/")
    seen[href] = name.strip()
for h, n in list(seen.items())[:40]:
    print(n, "->", h)

# fetch first series
if seen:
    url = list(seen.keys())[0]
    r = s.get(url, timeout=60)
    print("\nSAMPLE", url, r.status_code, len(r.text))
    (OUT / "series_sample.html").write_text(r.text, encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(r.text, "html.parser")
    # tables
    tables = soup.find_all("table")
    print("tables", len(tables))
    for ti, table in enumerate(tables[:3]):
        rows = table.find_all("tr")
        print(f" table{ti} rows", len(rows))
        for tr in rows[:5]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            print("  ", cells[:10])
    # product detail links
    details = re.findall(r'href="([^"]*(?:show-|a=show)[^"]*)"', r.text, re.I)
    print("detail links", len(details), details[:8])
    models = re.findall(r"\b(?:MER2?|ME2[PS]?|MARS|VENUS)[-A-Z0-9()/+]{3,}\b", r.text)
    print("models", len(set(models)), list(dict.fromkeys(models))[:20])
