"""Probe OPT AjaxHandler and parameter/download pages."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "opt"
BASE = "https://www.optmv.com"
SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/content/details88_255082.html",
        "X-Requested-With": "XMLHttpRequest",
    }
)


def main() -> None:
    # fetch AjaxHandler JS
    r = SESSION.get(f"{BASE}/ajax/AjaxHandler_OPT.js?v=20260610141010", timeout=40)
    print("AjaxHandler", r.status_code, len(r.content))
    (OUT / "AjaxHandler_OPT.js").write_text(r.text, encoding="utf-8", errors="replace")
    # find endpoints
    for m in re.finditer(r"""['\"](/[^'\"]*(?:ashx|aspx|php|api)[^'\"]*)['\"]""", r.text):
        print(" endpoint", m.group(1))
    for m in re.finditer(r"""(url\s*:\s*['\"][^'\"]+['\"]|action\s*:\s*['\"][^'\"]+['\"])""", r.text, re.I):
        print(" ", m.group(1)[:120])
    # function names related to product/param
    for m in re.finditer(r"function\s+(\w*[Pp]aram\w*|\w*[Pp]roduct\w*|\w*[Cc]amera\w*|\w*[Ll]ist\w*)", r.text):
        print(" fn", m.group(1))
    print("js sample keywords:")
    for kw in ["参数", "Param", "details88", "Product", "GetInfo", "型号", "分辨率"]:
        if kw.lower() in r.text.lower() or kw in r.text:
            print("  has", kw)
            idx = r.text.find(kw) if kw in r.text else r.text.lower().find(kw.lower())
            print("   ctx", r.text[max(0, idx - 80) : idx + 120].replace("\n", " "))

    # camera hub
    for path in [
        "/product/camera.html",
        "/content/download_details88_255082.html",
        "/content/details88_255082.html",
    ]:
        rr = SESSION.get(BASE + path, timeout=40)
        print("\n", path, rr.status_code, len(rr.content))
        (OUT / ("p_" + path.strip("/").replace("/", "_") + ".html")).write_text(
            rr.text, encoding="utf-8", errors="replace"
        )
        soup = BeautifulSoup(rr.text, "html.parser")
        print(" title", (soup.title.get_text(strip=True) if soup.title else "")[:60])
        # look for data-id, product id
        for attr in ["data-id", "data-pid", "data-cid", "data-classid", "classid", "infoid"]:
            for el in soup.find_all(attrs={attr: True})[:5]:
                print(" ", attr, el.get(attr), el.name)
        # script with id
        for sc in soup.find_all("script"):
            t = sc.string or ""
            if re.search(r"classid|infoid|productId|参数|GetParam|ajax", t, re.I):
                print(" script hit", t[:300].replace("\n", " "))

    # try common handler posts
    handlers = [
        "/ajax/AjaxHandler.ashx",
        "/Ajax/AjaxHandler.ashx",
        "/ajax/AjaxHandler_OPT.ashx",
        "/Ajax/AjaxHandler_OPT.ashx",
        "/ajax/Handler.ashx",
    ]
    payloads = [
        {"action": "GetProductParam", "id": "255082"},
        {"Action": "GetProductParam", "Id": "255082"},
        {"action": "GetInfo", "classid": "88", "id": "255082"},
        {"method": "GetProductSpec", "productId": "255082"},
        {"op": "param", "id": "255082"},
    ]
    for h in handlers:
        for p in payloads:
            try:
                rr = SESSION.post(BASE + h, data=p, timeout=20)
                if rr.status_code == 200 and len(rr.content) > 50 and "DOCTYPE" not in rr.text[:50]:
                    print("POST HIT", h, p, rr.status_code, rr.text[:200])
                else:
                    print("post", h, list(p.values())[0], rr.status_code, len(rr.content))
            except Exception as e:
                print("post fail", h, e)
            break  # one payload first per handler

    # scrape all details88 pages for models + try find param in page source
    sm = (OUT / "page_sitemap_xml.html").read_text(encoding="utf-8", errors="replace")
    d88 = sorted(set(re.findall(r"https://www\.optmv\.com/content/details88_\d+\.html", sm)))
    print("\nfetch", len(d88), "details88")
    models = []
    for u in d88:
        rr = SESSION.get(u, timeout=40)
        soup = BeautifulSoup(rr.text, "html.parser")
        text = soup.get_text(" ", strip=True)
        ms = re.findall(r"OPT-[A-Z0-9\-]+", text, re.I)
        title = ""
        for h in soup.find_all(["h1", "h2", "h3"]):
            ht = h.get_text(" ", strip=True)
            if "OPT-" in ht or "像素" in ht or "面阵" in ht:
                title = ht
                break
        print(u.split("_")[-1], title[:50], ms[:3], "len", len(rr.content))
        models.extend(ms)
        # param tab ajax hints
        for sc in soup.find_all("script"):
            t = sc.string or ""
            if "255" in t or "param" in t.lower() or "参数" in t:
                if len(t) < 2000:
                    print("  sc", t[:250].replace("\n", " "))
    print("all models", sorted(set(models)))

    # also try English site
    for u in [
        "https://en.optmv.com/",
        "https://en.optmv.com/product/camera.html",
        "https://www.optmv.com/en/",
        "https://www.optmv.com/EN/product/",
    ]:
        try:
            rr = SESSION.get(u, timeout=25)
            print("EN", rr.status_code, len(rr.content), rr.url)
        except Exception as e:
            print("EN fail", u, e)


if __name__ == "__main__":
    main()
