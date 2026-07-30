"""Fetch I-TEK PHP list endpoints that likely hold product rows."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "itek_probe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://www.i-tek.cn"
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/json,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": f"{BASE}/Product/Camera/AreaScanCameras/50",
        "X-Requested-With": "XMLHttpRequest",
    }
)

URLS = [
    f"{BASE}/list_product_series.php?c_id=50&c_pid=26",
    f"{BASE}/list_product_series.php?c_id=50&c_pid=26#pro_list_page_search",
    f"{BASE}/list_product_series.php?c_id=76&c_pid=26",
    f"{BASE}/list_product_series.php?c_id=157&c_pid=26",
    f"{BASE}/list_product_series.php?c_id=158&c_pid=26",
    f"{BASE}/list_product_columns.php?c_id=26&c_pid=2",
    f"{BASE}/list_txt.php?c_id=192",
    f"{BASE}/list_txt.php?c_id=193",
    f"{BASE}/list_txt.php?c_id=194",
    f"{BASE}/list_txt.php?c_id=190",
    f"{BASE}/list_txt.php?c_id=188",
    f"{BASE}/list_txt.php?c_id=186",
]


def analyze(name: str, text: str) -> None:
    soup = BeautifulSoup(text, "html.parser")
    tables = soup.find_all("table")
    print(" tables", len(tables))
    for i, t in enumerate(tables[:2]):
        rows = t.find_all("tr")
        print(f"  table{i} tr={len(rows)}")
        for ri, tr in enumerate(rows[:5]):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            print(f"   r{ri}", cells[:10])
    # product detail links
    links = []
    for a in soup.find_all("a", href=True):
        if re.search(r"product|detail|show|i_id|p_id", a["href"], re.I):
            links.append((a.get_text(" ", strip=True)[:40], a["href"][:120]))
    print(" detail-ish links", len(links))
    for t, h in links[:15]:
        print("  ", t, "->", h)
    models = re.findall(
        r"\b(?:[A-Z]{1,4}[-_]?)?(?:UA|UL|UC|UH|UP|ITK|ITEK|AS)[-_]?[A-Z0-9]{2,}[A-Z0-9.\-]*",
        text,
        re.I,
    )
    # also generic model in table first col patterns like XX-1234
    models2 = re.findall(r">\s*([A-Z]{2,}[-_][A-Z0-9.\-]{3,})\s*<", text)
    print(" models", list(dict.fromkeys(models + models2))[:25])


def main() -> None:
    # also extract ajax from cat html
    cat = (OUT / "cat_50.html").read_text(encoding="utf-8", errors="ignore")
    print("=== ajax patterns in cat_50")
    for pat in [
        r"list_[a-z_]+\.php[^\"'\s]*",
        r"url\s*[:=]\s*[\"'][^\"']+",
        r"ajax\([^)]{0,200}",
        r"\.load\([^)]{0,200}",
        r"fetch\([^)]{0,200}",
        r"c_id=\d+",
        r"c_pid=\d+",
    ]:
        hits = list(dict.fromkeys(re.findall(pat, cat, re.I)))
        if hits:
            print(pat, hits[:20])

    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40)
        except Exception as e:
            print("ERR", e)
            continue
        print("status", r.status_code, "len", len(r.content), "ct", (r.headers.get("content-type") or "")[:40])
        name = re.sub(r"[^\w]+", "_", u.split("?")[0].split("/")[-1] + "_" + (u.split("?")[-1] if "?" in u else ""))
        (OUT / f"{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code == 200 and len(r.text) > 50:
            analyze(name, r.text)
            print(" head", r.text[:300].replace("\n", " "))


if __name__ == "__main__":
    main()
