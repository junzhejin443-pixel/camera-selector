"""Reparse cached CIS detail HTML without re-fetching."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from scrapers.brands.cis.adapter import (
    DEFAULT_OFFLINE,
    RAW_DIR,
    CLEAN_DIR,
    dedupe,
    fill_from_siblings,
    load_offline,
    parse_detail_page,
    parse_list_cards,
    write_outputs,
)


def main() -> None:
    list_html = (RAW_DIR / "camera_list.html").read_text(encoding="utf-8", errors="ignore")
    list_rows = parse_list_cards(list_html)
    by: dict[str, dict] = {}
    for r in list_rows:
        k = (r.get("model") or "").upper()
        by[k] = {kk: vv for kk, vv in r.items() if not str(kk).startswith("_")}

    for p in sorted(RAW_DIR.glob("detail_*.html")):
        slug = p.stem.replace("detail_", "")
        url = f"https://www.ciscorp.co.jp/en/product/camera/{slug}"
        part = parse_detail_page(p.read_text(encoding="utf-8", errors="ignore"), url)
        for r1 in part:
            key = (r1.get("model") or "").upper()
            if key in by:
                base = by[key]
                prefer = {
                    "sensor",
                    "sensor_raw",
                    "res_w",
                    "res_h",
                    "res_text",
                    "pixel_um",
                    "fps",
                    "shutter",
                    "optical_format",
                    "lens_mount",
                    "chip_vendor_guess",
                    "mp",
                    "status",
                    "source",
                    "interface",
                    "color",
                    "color_zh",
                }
                for k, v in r1.items():
                    if v not in (None, "") and (base.get(k) in (None, "") or k in prefer):
                        base[k] = v
                base["status"] = "online_detail"
                base["source"] = "ciscorp.co.jp/detail"
            else:
                by[key] = r1

    rows = list(by.values())
    fill_from_siblings(rows)
    offline = load_offline(DEFAULT_OFFLINE)
    online_keys = {re.sub(r"\s+", "", (r.get("model") or "").upper()) for r in rows}
    extra = [
        r
        for r in offline
        if re.sub(r"\s+", "", (r.get("model") or "").upper()) not in online_keys
    ]
    print(f"[offline] extra={len(extra)}")
    rows.extend(extra)
    rows = dedupe(rows)
    write_outputs(rows)
    clean = json.loads((CLEAN_DIR / "cis_cameras.json").read_text(encoding="utf-8"))
    print("n", len(clean))
    print("sensor", Counter(r.get("sensor") for r in clean).most_common(12))
    print("iface", Counter(r.get("interface") for r in clean))
    print("color", Counter(r.get("color") for r in clean))
    print("status", Counter(r.get("status") for r in clean))
    print("no res", [r["model"] for r in clean if not r.get("res_w")])
    print("no sensor", [r["model"] for r in clean if not r.get("sensor")])
    n_res = sum(1 for r in clean if r.get("res_w"))
    n_s = sum(1 for r in clean if r.get("sensor"))
    n_f = sum(1 for r in clean if r.get("fps") is not None)
    print(f"summary res={n_res} sensor={n_s} fps={n_f}")


if __name__ == "__main__":
    main()
