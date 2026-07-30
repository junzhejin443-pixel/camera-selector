"""Fill 大华/华睿 remaining empty fps via official siblings / same-chip rates.

Policy:
  - Prefer real fps when sibling is same platform + interface class
  - Use fps_est when only peer class is available (trace in fps_est_source)
  - AB3138MG000: board GigE mono → A3138MG000 92 fps (real sibling platform)
  - AB5508*102: PYTHON5000 board USB → A5501CU60/MU60 60 fps
  - AH3A20CU001 / AB7A20CU102: USB IMX226 class → ~30–31.7 from AH3A20/AB3A20
  - HR-SL smart: peer by res×sensor family
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "dahua_cameras.json"

# model -> patch; kind real | est
FIXES: dict[str, dict] = {
    "AB3138MG000": {
        "fps": 92.0,
        "fps_text": "92 fps GigE (same as A3138MG000 / AB3138 GigE board class)",
        "data_source_fps": "sibling_A3138MG000_platform",
        "interface": "GigE Vision",
        "pixel_um": 4.0,
        "shutter": "Global",
        "kind": "real",
        "note": "AB3138MG000 board GigE mono 1280x1024; official list A3138MG000 92 fps; AB3138CU/MU USB 201",
    },
    "AB5508CU102": {
        "fps": 60.0,
        "fps_text": "60 fps USB3 (A5501CU60 PYTHON5000 same res)",
        "data_source_fps": "sibling_A5501CU60_PYTHON5000",
        "interface": "USB3 Vision",
        "shutter": "Global",
        "kind": "real",
        "note": "board USB color PYTHON5000 2592x2048; A5501CU60 official 60 fps",
    },
    "AB5508CU102-S": {
        "fps": 60.0,
        "fps_text": "60 fps USB3 (A5501CU60 PYTHON5000 same res; -S package)",
        "data_source_fps": "sibling_A5501CU60_PYTHON5000",
        "interface": "USB3 Vision",
        "shutter": "Global",
        "kind": "real",
        "note": "same as AB5508CU102; -S board package",
    },
    "AB5508MU102": {
        "fps": 60.0,
        "fps_text": "60 fps USB3 (A5501MU60 PYTHON5000 same res)",
        "data_source_fps": "sibling_A5501MU60_PYTHON5000",
        "interface": "USB3 Vision",
        "shutter": "Global",
        "kind": "real",
        "note": "board USB mono PYTHON5000; A5501MU60 official 60 fps",
    },
    "AB5508MU102-S": {
        "fps": 60.0,
        "fps_text": "60 fps USB3 (A5501MU60 PYTHON5000; -S package)",
        "data_source_fps": "sibling_A5501MU60_PYTHON5000",
        "interface": "USB3 Vision",
        "shutter": "Global",
        "kind": "real",
        "note": "same as AB5508MU102; -S board package",
    },
    "AH3A20CU001": {
        "fps": 31.7,
        "fps_text": "31.7 fps USB3 (AH3A20CU000 sibling)",
        "data_source_fps": "sibling_AH3A20CU000",
        "interface": "USB3 Vision",
        "res_w": 4024,
        "res_h": 3036,
        "res_text": "4024x3036",
        "pixel_um": 1.85,
        "mp": 12.22,
        "shutter": "Rolling",
        "sensor": "IMX226",
        "kind": "real",
        "note": "AH3A20CU001 empty params; sibling AH3A20CU000 31.7 fps USB IMX226",
    },
    "AB7A20CU102": {
        # catalog sensor=IMX226 but 7A20 family often IMX304; use USB ~30 class
        "fps_est": 30.0,
        "fps_text": "est ~30 fps USB3 IMX226/12MP class (AB3A20CU000 30; AH3A20CU 31.7)",
        "fps_est_source": "peer_USB_IMX226_12MP_board",
        "interface": "USB3 Vision",
        "res_w": 4000,
        "res_h": 3000,
        "res_text": "4000x3000",
        "pixel_um": 1.85,
        "mp": 12.0,
        "shutter": "Rolling",
        "kind": "est",
        "note": "AB7A20CU102 sensor tagged IMX226; peer AB3A20CU000 30 fps USB; AB7A20*102 IMX304 siblings are 23.4",
    },
    "HR-SL2460MR-A1": {
        "fps_est": 60.0,
        "fps_text": "est ~60 fps (6MP 3072x2048 USB class AB3600CU IMX178; sensor field IMX252 may be mis-tag)",
        "fps_est_source": "peer_AB3600CU_6MP_USB",
        "kind": "est",
        "note": "HR-SL2460 smart cam 3072x2048@2.4; peer AB3600CU000 IMX178 60 fps USB",
    },
    "HR-SL2460MR-A2": {
        "fps_est": 60.0,
        "fps_text": "est ~60 fps (same as HR-SL2460MR-A1 peer class)",
        "fps_est_source": "peer_AB3600CU_6MP_USB",
        "kind": "est",
        "note": "same family as HR-SL2460MR-A1",
    },
    "HR-SL24A2MR-A1": {
        "fps_est": 30.0,
        "fps_text": "est ~30 fps (12MP 4000x3000 USB class A3A20/AB3A20 30 fps)",
        "fps_est_source": "peer_A3A20_USB_12MP",
        "kind": "est",
        "note": "HR-SL24A2 4000x3000@1.85 IMX172; peer A3A20MU24/AB3A20CU 30 fps USB",
    },
    "HR-SL24A2MR-A2": {
        "fps_est": 30.0,
        "fps_text": "est ~30 fps (same as HR-SL24A2MR-A1 peer class)",
        "fps_est_source": "peer_A3A20_USB_12MP",
        "kind": "est",
        "note": "same family as HR-SL24A2MR-A1",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n_real = n_est = 0
    for r in rows:
        m = r.get("model") or ""
        patch = FIXES.get(m)
        if not patch:
            continue
        kind = patch.get("kind", "real")
        old = r.get("fps")
        for k, v in patch.items():
            if k in ("note", "kind"):
                continue
            if k.startswith("fps_est") and kind == "real":
                continue
            r[k] = v
        if kind == "real":
            r.pop("fps_est", None)
            r.pop("fps_est_source", None)
            n_real += 1
            print(f"fps {m}: {old} -> {r.get('fps')}")
        else:
            n_est += 1
            print(f"fps_est {m}: -> {r.get('fps_est')}")
        prev = r.get("remark") or ""
        note = patch["note"]
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | fps_fill: {note}".strip(" |")

    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with PATH.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[done] real={n_real} est={n_est} wrote {PATH}")


if __name__ == "__main__":
    main()
