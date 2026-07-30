"""Parse 汇川 detail pages + collect all area-scan product IDs."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "inovance"
BASE = "http://www.inovance-iv.cn"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
)


def main() -> None:
    html = Path("scrapers/storage/raw/inovance/detail_sample.html").read_text(
        encoding="utf-8", errors="replace"
    )
    # URLs
    for m in re.finditer(r"""['\"]([^'\"]{5,120})['\"]""", html):
        u = m.group(1)
        if re.search(r"api|param|ajax|detail|product|goods", u, re.I) and not u.startswith(
            ("data:", "#", "javascript")
        ):
            if re.search(r"\.(js|css|png|jpg|gif|woff)", u, re.I):
                continue
            print("url", u)

    soup = BeautifulSoup(html, "html.parser")
    for sc in soup.find_all("script"):
        t = sc.string or sc.get_text() or ""
        if re.search(r"param|参数|productId|goodsId|detail", t, re.I) and 40 < len(t) < 5000:
            print("SCRIPT", t[:500].replace("\n", " "))

    # collect from sitemap: all products_detail under area lists 2 and 3
    sm = (OUT / "sitemap.xml").read_text(encoding="utf-8", errors="replace")
    all_details = sorted(set(re.findall(r"http://www\.inovance-iv\.cn/products_detail/[^<]+\.html", sm)))
    print("sitemap details", len(all_details))

    area_ids: set[str] = set()
    for path in ["/products_list/2.html", "/products_list/3.html"]:
        r = SESSION.get(BASE + path, timeout=40)
        ids = re.findall(r"/products_detail/([0-9]+)\.html", r.text)
        print(path, "ids", len(set(ids)))
        area_ids.update(ids)
        # product titles from list
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            if "products_detail" in a["href"]:
                # look for name nearby
                block = a.find_parent(["li", "div", "dl"])
                title = ""
                if block:
                    title = block.get_text(" ", strip=True)[:100]
                # also img alt / title attr
                if a.get("title"):
                    title = a["title"] + " " + title
                if re.search(r"IC\d|GM|GC", title + a.get_text()):
                    print("  card", a["href"][-30:], title[:60])

    print("area product ids", len(area_ids))

    # parse multiple details for structured fields
    rows = []
    for i, pid in enumerate(sorted(area_ids)[:8]):
        url = f"{BASE}/products_detail/{pid}.html"
        r = SESSION.get(url, timeout=40)
        soup = BeautifulSoup(r.text, "html.parser")
        text = soup.get_text("\n", strip=True)
        title = soup.title.get_text(strip=True) if soup.title else ""
        model = None
        m = re.search(r"型号[：:]\s*([A-Za-z0-9\-]+)", text)
        if m:
            model = m.group(1)
        if not model:
            m = re.search(r"商品名称[：:]\s*([A-Za-z0-9\-]+)", text)
            if m:
                model = m.group(1)
        if not model and title:
            model = title.split("-")[0].strip()
        # summary line: 面阵相机-黑白-Gige-130万-1/2" cmos
        summary = None
        m = re.search(r"面阵相机[^\n]{5,80}", text)
        if m:
            summary = m.group(0)
        vendor = None
        m = re.search(r"厂商[：:]\s*([^\n]+)", text)
        if m:
            vendor = m.group(1).strip()
        ptype = None
        m = re.search(r"类型[：:]\s*([^\n]+)", text)
        if m:
            ptype = m.group(1).strip()
        print(f"\n{i} {pid} model={model} vendor={vendor} type={ptype}")
        print("  summary", summary)
        print("  title", title[:60])
        rows.append(
            {
                "id": pid,
                "model": model,
                "vendor": vendor,
                "type": ptype,
                "summary": summary,
                "url": url,
            }
        )

    (OUT / "probe_rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # try find 详细参数 tab content in page source (hidden)
    r = SESSION.get(f"{BASE}/products_detail/{sorted(area_ids)[0]}.html", timeout=40)
    if "详细参数" in r.text:
        idx = r.text.find("详细参数")
        print("html around 详细参数", r.text[idx : idx + 800])


if __name__ == "__main__":
    import json

    main()
