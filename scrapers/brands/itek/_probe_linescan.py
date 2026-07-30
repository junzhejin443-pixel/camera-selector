"""Probe i-tek.cn line-scan categories and list API."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.i-tek.cn"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "itek"
OUT.mkdir(parents=True, exist_ok=True)

S = requests.Session()
S.headers.update(
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": BASE,
        "Referer": f"{BASE}/Product/Camera/LineScanCameras/49",
    }
)


def main() -> None:
    r = S.get(f"{BASE}/Product/Camera/LineScanCameras", timeout=50)
    html = r.text
    (OUT / "linescan_hub.html").write_text(html[:500000], encoding="utf-8", errors="replace")
    print("hub", r.status_code, len(html))

    apis = sorted(set(re.findall(r"list_api[\w./-]+\.php", html, re.I)))
    print("apis", apis)
    cpids = sorted(set(re.findall(r"c_pid['\"\s:=]+(\d+)", html, re.I)))
    cids = sorted(set(re.findall(r"c_id['\"\s:=]+(\d+)", html, re.I)))
    print("c_pid", cpids)
    print("c_id", cids)

    # also check category page 49
    r2 = S.get(f"{BASE}/Product/Camera/LineScanCameras/49", timeout=50)
    html2 = r2.text
    (OUT / "linescan_cat49.html").write_text(html2[:400000], encoding="utf-8", errors="replace")
    apis2 = sorted(set(re.findall(r"list_api[\w./-]+\.php", html2, re.I)))
    print("cat49 apis", apis2)
    for m in re.findall(r".{0,40}list_api[\w./-]+\.php.{0,80}", html2):
        print(" ctx", m.replace("\n", " ")[:160])
    for m in re.findall(r"c_pid\s*[:=]\s*['\"]?\d+|c_id\s*[:=]\s*['\"]?\d+", html2):
        print(" id", m)

    candidates = apis2 or apis or [
        "list_api_product_camera_line_filter.php",
        "list_api_product_camera_linescan_filter.php",
        "list_api_product_camera_area_filter.php",
        "list_api_product_filter.php",
    ]
    # ensure full paths without leading junk
    candidates = [c.lstrip("/") for c in candidates]
    candidates = list(dict.fromkeys(candidates))

    cats = [49, 134, 136, 180, 179, 25]
    pids = [2, 25, 26, 0]
    for api in candidates:
        for c_id in cats:
            for c_pid in pids:
                try:
                    rr = S.post(
                        f"{BASE}/{api}",
                        data={
                            "page": 1,
                            "c_id": c_id,
                            "c_pid": c_pid,
                            "resolution_area": "",
                            "sensor": "",
                            "color": "",
                            "frame_rate": "",
                            "data_interface": "",
                            "line_rate": "",
                            "resolution": "",
                        },
                        timeout=40,
                    )
                except Exception as e:
                    print("ERR", api, c_id, c_pid, e)
                    continue
                try:
                    j = rr.json()
                except Exception:
                    j = None
                total = None
                n_items = 0
                if isinstance(j, dict):
                    total = j.get("total_count") or j.get("count") or j.get("total")
                    rd = j.get("re_data") or j.get("data") or []
                    if isinstance(rd, list):
                        n_items = len(rd)
                if rr.status_code == 200 and (total or n_items):
                    print(
                        f"HIT {api} c_id={c_id} c_pid={c_pid} "
                        f"total={total} n={n_items} keys={list(j)[:10] if isinstance(j, dict) else None}"
                    )
                    if isinstance(j, dict) and n_items:
                        (OUT / f"line_probe_{c_id}_{c_pid}.json").write_text(
                            json.dumps(j, ensure_ascii=False, indent=2)[:80000],
                            encoding="utf-8",
                        )
                        item = (j.get("re_data") or j.get("data") or [{}])[0]
                        print(
                            "  sample",
                            item.get("i_title") or item.get("title"),
                            item.get("i_id"),
                        )
                        # only first hit per cat to reduce noise
                        break
            else:
                continue
            break


if __name__ == "__main__":
    main()
