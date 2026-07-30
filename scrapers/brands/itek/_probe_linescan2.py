"""Fetch all line-scan cats and dump one full item shape."""
from __future__ import annotations

import json
from pathlib import Path

import requests

BASE = "https://www.i-tek.cn"
API = f"{BASE}/list_api_product_camera_filter.php"
OUT = Path(__file__).resolve().parents[2] / "storage" / "raw" / "itek"

CATS = [
    (49, "2K"),
    (134, "4K"),
    (136, "8K"),
    (180, "16K"),
    (179, "SWIR"),
    (25, "ALL?"),
]

S = requests.Session()
S.headers.update(
    {
        "User-Agent": "Mozilla/5.0 Chrome/122",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Origin": BASE,
        "Referer": f"{BASE}/Product/Camera/LineScanCameras/49",
    }
)


def fetch(c_id: int, c_pid: int, page: int = 1) -> dict:
    r = S.post(
        API,
        data={
            "page": page,
            "c_id": c_id,
            "c_pid": c_pid,
            "resolution_area": "",
            "sensor": "",
            "color": "",
            "frame_rate": "",
            "data_interface": "",
        },
        timeout=50,
    )
    r.raise_for_status()
    return r.json()


def main() -> None:
    for c_pid in (2, 25):
        print(f"===== c_pid={c_pid}")
        for c_id, name in CATS:
            try:
                j = fetch(c_id, c_pid)
            except Exception as e:
                print(c_id, name, "ERR", e)
                continue
            total = j.get("total_count")
            n = len(j.get("re_data") or [])
            print(f"  {c_id:4d} {name:6s} total={total} n={n} status={j.get('status')}")
            if n:
                (OUT / f"line_cat_{c_id}_pid{c_pid}.json").write_text(
                    json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                item = j["re_data"][0]
                print("   title", item.get("i_title"), "id", item.get("i_id"))
                # show param keys
                from scrapers.brands.itek.adapter import params_from_item

                p = params_from_item(item)
                print("   params", list(p.keys())[:25])
                for k in (
                    "型号",
                    "分辨率",
                    "像素大小",
                    "最大行频",
                    "行频",
                    "数据接口",
                    "图像模式",
                    "传感器类型",
                    "镜头接口",
                ):
                    if k in p or any(k in kk for kk in p):
                        # find
                        for kk, vv in p.items():
                            if k in kk:
                                print(f"    {kk} = {vv[:80]}")


if __name__ == "__main__":
    main()
