"""Fetch Allied Vision camera-selector data endpoints."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "avt_probe"
OUT.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan",
    }
)

BASE = "https://www.alliedvision.com"
CANDIDATES = [
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/cameradata",
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/cameradata.json",
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/allsubmenus",
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/camera-data",
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan/data",
    f"{BASE}/_resources/app/client/dist/assets/main.js-CJiYsQQm.js",
    f"{BASE}/en/products/area-scan-cameras/camera-selector-area-scan?tx_avcameraselector_cameraselector%5Baction%5D=cameradata",
    # typo3 style
    f"{BASE}/index.php?id=cameradata",
    # manta listing
    f"{BASE}/en/products/area-scan-cameras/manta",
    f"{BASE}/en/products/area-scan-cameras/alvium",
    f"{BASE}/en/products/area-scan-cameras/mako",
]


def main() -> None:
    for u in CANDIDATES:
        print("\n===", u)
        try:
            r = S.get(u, timeout=45, allow_redirects=True)
        except Exception as e:
            print("ERR", e)
            continue
        ct = r.headers.get("content-type", "")
        print("status", r.status_code, "len", len(r.content), "ct", ct[:60], "final", r.url[:120])
        name = "d_" + re.sub(r"[^\w]+", "_", u)[-70:]
        raw = r.content
        # save
        if "json" in ct or (raw[:1] in (b"{", b"[")):
            path = OUT / f"{name}.json"
            path.write_bytes(raw)
            try:
                data = r.json()
                print("json type", type(data).__name__)
                if isinstance(data, list):
                    print("list len", len(data))
                    if data:
                        print("keys0", list(data[0].keys())[:30] if isinstance(data[0], dict) else data[0])
                elif isinstance(data, dict):
                    print("keys", list(data.keys())[:40])
                    for k, v in list(data.items())[:5]:
                        if isinstance(v, list):
                            print(f"  {k}: list[{len(v)}]")
                        elif isinstance(v, dict):
                            print(f"  {k}: dict keys {list(v.keys())[:10]}")
                        else:
                            print(f"  {k}:", str(v)[:80])
            except Exception as e:
                print("json parse fail", e)
        else:
            text = r.text
            path = OUT / f"{name}.html"
            path.write_text(text, encoding="utf-8", errors="ignore")
            # search endpoints in js
            if u.endswith(".js") or "main.js" in u:
                hits = re.findall(r"[\"'](/?[^\"']*(?:camera|selector|product)[^\"']*)[\"']", text, re.I)
                print("js path hits", list(dict.fromkeys(hits))[:40])
                hits2 = re.findall(r"[\"'](https?://[^\"']+)[\"']", text)
                av = [h for h in hits2 if "allied" in h or "camera" in h.lower()]
                print("js url hits", list(dict.fromkeys(av))[:20])
            # product view links
            views = re.findall(r"/en/products/area-scan-cameras/[^\"'\s]+/view/\d+", text)
            print("view links", len(set(views)), list(set(views))[:8])
            cams = re.findall(r"/en/camera-selector/detail/[^\"'\s]+", text)
            print("detail links", len(set(cams)), list(set(cams))[:8])


if __name__ == "__main__":
    main()
