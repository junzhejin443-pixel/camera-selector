"""Probe Allied Vision official site for camera list/API endpoints."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "avt_probe"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
)

URLS = [
    "https://www.alliedvision.com/",
    "https://www.alliedvision.com/en/products/area-scan-cameras/",
    "https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan",
    "https://www.alliedvision.com/en/products/cameras/alvium-cameras/",
    "https://www.alliedvision.cn/cn/products/area-scan-cameras/camera-selector-area-scan",
    "https://www.alliedvision.com/en/support/technical-library/",
]


def save(name: str, text: str) -> None:
    (OUT / name).write_text(text, encoding="utf-8", errors="ignore")


def analyze(url: str) -> None:
    print("\n===", url)
    try:
        r = S.get(url, timeout=40, allow_redirects=True)
    except Exception as e:
        print("ERR", type(e).__name__, e)
        return
    print("status", r.status_code, "len", len(r.text), "final", r.url)
    slug = re.sub(r"[^\w]+", "_", url)[-70:]
    save(f"page_{slug}.html", r.text)
    if r.status_code != 200 or "Just a moment" in r.text:
        print("blocked or not ok")
        return

    soup = BeautifulSoup(r.text, "html.parser")
    scripts = []
    for sc in soup.find_all("script", src=True):
        scripts.append(sc["src"])
    print("script_srcs", len(scripts))
    for src in scripts:
        low = src.lower()
        if any(k in low for k in ("app", "main", "chunk", "product", "camera", "selector", "bundle", "typo")):
            print("  ", src[:160])

    for sc in soup.find_all("script"):
        t = sc.string or ""
        if not t or len(t) < 40:
            continue
        if any(k in t.lower() for k in ("alvium", "manta", "camera selector", "__next", "nuxt", "productlist")):
            print("inline hit len", len(t))
            print(t[:400].replace("\n", " "))
            save(f"inline_{slug}.js", t)

    for pat_name, pat in [
        ("api", r"/api/[^\s\"']+"),
        ("json", r"[^\s\"']+\.json"),
        ("ajax", r"[^\s\"']*ajax[^\s\"']*"),
        ("typo3", r"[^\s\"']*typo3[^\s\"']*"),
        ("selector", r"[^\s\"']*camera-selector[^\s\"']*"),
        ("graphql", r"[^\s\"']*graphql[^\s\"']*"),
    ]:
        hits = list(dict.fromkeys(re.findall(pat, r.text, re.I)))
        if hits:
            print(pat_name, hits[:15])

    # product family links
    fam = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True)
        if re.search(r"alvium|manta|mako|goldeye|bonito|prosilica|guppy|stingray", href + " " + text, re.I):
            fam.append((text[:50], href[:120]))
    print("family links", len(fam))
    for t, h in fam[:20]:
        print(" ", t, "->", h)


def try_common_apis() -> None:
    candidates = [
        "https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan?type=98",
        "https://www.alliedvision.com/api/cameras",
        "https://www.alliedvision.com/api/products",
        "https://www.alliedvision.com/en/api/camera-selector",
        "https://www.alliedvision.com/fileadmin/camera_selector/cameras.json",
        "https://www.alliedvision.com/fileadmin/user_upload/camera_selector/data.json",
        "https://www.alliedvision.com/typo3conf/ext/av_cameraselector/Resources/Public/Data/cameras.json",
        "https://www.alliedvision.com/typo3temp/assets/cameras.json",
        "https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan/index.json",
        "https://www.alliedvision.cn/cn/products/area-scan-cameras/camera-selector-area-scan",
    ]
    print("\n=== API guesses")
    for u in candidates:
        try:
            r = S.get(u, timeout=20)
            ct = r.headers.get("content-type", "")
            print(r.status_code, len(r.content), ct[:40], u[:100])
            if r.status_code == 200 and len(r.content) > 200:
                name = "api_" + re.sub(r"[^\w]+", "_", u)[-60:]
                if "json" in ct or r.text.strip()[:1] in "[{":
                    save(name + ".json", r.text)
                else:
                    save(name + ".html", r.text[:200000])
        except Exception as e:
            print("ERR", u, e)


def main() -> None:
    for u in URLS:
        analyze(u)
    try_common_apis()


if __name__ == "__main__":
    main()
