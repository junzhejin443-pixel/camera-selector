"""Probe Basler Magento categories for line-scan (racer / racer 2)."""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "basler"
OUT.mkdir(parents=True, exist_ok=True)

STORE = "emea_en"
LOCALE = "en"
LIST_URL = "https://www.baslerweb.com/api/magento/products"

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json,text/html,*/*",
    }
)


def fetch(category_id: str, page: int = 1) -> dict:
    filters = {
        "sort_dir": ["asc"],
        "page": [str(page)],
        "category_id": [str(category_id)],
    }
    q = urllib.parse.quote(json.dumps(filters, separators=(",", ":")))
    url = f"{LIST_URL}?store={STORE}&locale={LOCALE}&filters={q}"
    r = S.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def main() -> None:
    # scan category ids near 185
    for cid in range(170, 220):
        try:
            data = fetch(str(cid), 1)
        except Exception as e:
            continue
        total = data.get("total_count") or 0
        items = data.get("items") or []
        if not total and not items:
            continue
        names = [it.get("name") for it in items[:3]]
        # line scan hints
        blob = " ".join(str(n) for n in names)
        flag = ""
        if re.search(r"ra[Ll]|r2[Ll]|racer|line", blob):
            flag = " *** LINE? ***"
        print(f"cid={cid} total={total} sample={names}{flag}")
        if flag or re.search(r"ra[Ll]|r2[Ll]", blob):
            (OUT / f"line_list_{cid}_p001.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    # also try known shop URLs / category pages
    for path in [
        "https://www.baslerweb.com/en/cameras/line-scan-cameras/",
        "https://www.baslerweb.com/en/cameras/racer/",
        "https://www.baslerweb.com/en/shop/catalogsearch/result/?q=racer",
    ]:
        r = S.get(path, timeout=40, allow_redirects=True)
        print("page", r.status_code, len(r.content), r.url[:90])
        if r.status_code == 200:
            ids = re.findall(r"category_id[\"'=:\s]+(\d+)|categoryId[\"'=:\s]+(\d+)", r.text)
            flat = [a or b for a, b in ids]
            print("  cat ids", sorted(set(flat))[:20])
            models = re.findall(r"\b(ra[Ll]|r2[Ll])[A-Za-z0-9\-]+", r.text)
            print("  models sample", sorted(set(models))[:15])


if __name__ == "__main__":
    main()
