"""Probe Omron / Sentech industrial camera product sources."""
from __future__ import annotations

import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "omron_probe"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/json,*/*",
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8,zh;q=0.7",
    }
)

URLS = [
    "https://www.ia.omron.com/products/category/sensors/vision-sensors_machine-vision-systems/industrial-cameras/index.html",
    "https://www.ia.omron.com/products/category/sensors/vision-sensors_machine-vision-systems/industrial-cameras/gig-e-vision/index.html",
    "https://automation.omron.com/en/us/products/family/STGE",
    "https://automation.omron.com/en/us/products/family/STCL",
    "https://www.sentech-web.jp/en/",
    "https://www.sentech-web.jp/en/products/",
    "https://www.sentech.co.jp/en/products/",
    "https://www.omron.com.cn/",
    "https://www.fa.omron.com.cn/products/category/sensors/vision-sensors_machine-vision-systems/industrial-cameras/index.html",
]


def main() -> None:
    for u in URLS:
        print("\n===", u)
        try:
            r = S.get(u, timeout=40, allow_redirects=True)
        except Exception as e:
            print("ERR", type(e).__name__, e)
            continue
        cf = "Just a moment" in r.text or r.status_code == 403
        print(r.status_code, len(r.content), "CF" if cf else "ok", r.url[:100])
        name = re.sub(r"[^\w]+", "_", u)[-70:]
        (OUT / f"p_{name}.html").write_text(r.text, encoding="utf-8", errors="ignore")
        if r.status_code != 200 or cf:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        print("title", (soup.title.string if soup.title else "")[:90])
        for pat in [
            r"/api/[^\s\"']+",
            r"[^\s\"']+\.json",
            r"product[^\s\"']*list[^\s\"']*",
            r"STC-[A-Z0-9]+",
        ]:
            hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
            if hits:
                print("pat", pat[:30], hits[:12], "count", len(hits))
        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            t = a.get_text(" ", strip=True)
            if re.search(r"camera|STC|GigE|USB|industrial|面阵|工业相机", href + " " + t, re.I):
                links.append((t[:50], href[:120]))
        print("links", len(links))
        for t, h in links[:18]:
            print(" ", t, "->", h)


if __name__ == "__main__":
    main()
