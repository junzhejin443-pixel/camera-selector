import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "mindvision_probe"
OUT.mkdir(parents=True, exist_ok=True)
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 Chrome/120"})

urls = [
    "https://www.mindvision.com.cn/wp-json/wp/v2/categories?per_page=100",
    "https://www.mindvision.com.cn/wp-json/wp/v2/categories?search=面阵&per_page=50",
    "https://www.mindvision.com.cn/wp-json/wp/v2/posts?per_page=20&_fields=id,link,title,categories",
    "https://www.mindvision.com.cn/archives/category/product/changguimanzhenggongyexiangji",
    "https://www.mindvision.com.cn/archives/category/product/changguimanzhenggongyexiangji/gigegongyexiangji",
    "https://www.mindvision.com.cn/archives/11640",
    "https://www.mindvision.com.cn/wp-json/wp/v2/posts?categories=0&per_page=5",
]

for u in urls:
    try:
        r = s.get(u, timeout=50)
    except Exception as e:
        print("ERR", u, e)
        continue
    print("====", r.status_code, u[:100], len(r.text), r.headers.get("content-type", "")[:40])
    ct = r.headers.get("content-type", "")
    if "json" in ct:
        try:
            d = r.json()
            if isinstance(d, list):
                print(" list", len(d))
                for item in d[:15]:
                    print(
                        " ",
                        item.get("id"),
                        item.get("name") or (item.get("title") or {}).get("rendered"),
                        item.get("count"),
                        item.get("slug"),
                        item.get("link"),
                    )
            else:
                print(str(d)[:400])
        except Exception as e:
            print("json err", e, r.text[:200])
        continue
    (OUT / "page_sample.html").write_text(r.text, encoding="utf-8", errors="ignore")
    # product links
    links = re.findall(r"https://www\.mindvision\.com\.cn/archives/\d+", r.text)
    print(" archives", len(set(links)), list(sorted(set(links), key=lambda x: int(x.rsplit("/", 1)[-1])))[:15])
    # models
    models = re.findall(r"MV-[A-Z0-9\-]+", r.text)
    print(" models", len(set(models)), list(sorted(set(models)))[:15])
    soup = BeautifulSoup(r.text, "html.parser")
    for tr in soup.select("table tr")[:12]:
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        if any(cells):
            print(" T", cells[:10])
    # specs labels
    for lab in ["分辨率", "传感器", "帧率", "像元", "接口", "快门", "黑白"]:
        if lab in r.text:
            print(" has", lab)
