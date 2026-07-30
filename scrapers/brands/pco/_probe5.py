import re
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "pco"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
)

r = SESSION.get("https://www.excelitas.com/product-category/industrial-cameras", timeout=50)
print("status", r.status_code, "len", len(r.content))
(OUT / "cat_industrial.html").write_text(r.text, encoding="utf-8", errors="replace")
print("product count", r.text.count("/product/"))
print("pco count", r.text.lower().count("pco"))
# find product/pco
ms = re.findall(r"/product/[a-zA-Z0-9\-]+", r.text)
print("paths", len(ms), sorted(set(ms))[:30])
# drupal json
if "jsonapi" in r.text.lower():
    print("has jsonapi")
ms2 = re.findall(r"https://www\.excelitas\.com/product/[a-zA-Z0-9\-]+", r.text)
print("abs", sorted(set(ms2)))
print(r.text[8000:9000])
