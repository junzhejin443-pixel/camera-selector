"""Fix 大华 exception rows per verified platform rules.

1) AB3138MG000: clear wrong IMX426; restore 1.3MP 1280x1024;
   sensor left as dual-candidate (no pixel_um → cannot pick PYTHON1300 vs SC130GS).
2) A3138* with pixel 4.0 / official SS datasheet → keep SC130GS (not dual).
3) AE3139*-NOPOE: clear IMX426; EV76C560 + 1280x1024 @5.3 (user platform claim).
4) AB5508*102: keep PYTHON5000; fill 2592x2048 @4.8 1" Global.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "dahua_cameras.json"


def note(r: dict, text: str) -> None:
    prev = r.get("remark") or ""
    if text in prev:
        return
    r["remark"] = f"{prev} | {text}".strip(" |")


def apply(r: dict, patch: dict, source: str, conf: str) -> None:
    old = r.get("sensor")
    for k, v in patch.items():
        r[k] = v
    sens = r.get("sensor")
    if sens and "/" not in str(sens):
        r["chip_vendor_guess"] = guess_sensor_vendor(sens) or r.get("chip_vendor_guess")
    elif sens and "PYTHON" in str(sens).upper() and "SC130" in str(sens).upper():
        r["chip_vendor_guess"] = "onsemi/SmartSens"
    r["sensor_confidence"] = conf
    r["sensor_source"] = source
    r["_sensor_source"] = source
    note(r, f"sensor_fix: {old} -> {r.get('sensor')}; {source}")


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0

    for r in rows:
        m = r.get("model") or ""

        # --- AB3138MG000: dual candidate, fill geometry only ---
        if m == "AB3138MG000":
            apply(
                r,
                {
                    "sensor": "PYTHON1300/SC130GS",
                    "res_w": 1280,
                    "res_h": 1024,
                    "res_text": "1280x1024",
                    "mp": 1.31,
                    "shutter": "Global",
                    # no pixel_um: 4.8 vs 4.0 is exactly the PYTHON1300 vs SC130GS fork
                    "optical_format": None,
                },
                "platform_3138_dual_candidate_no_pixel",
                "medium",
            )
            note(
                r,
                "3138=1.3MP GS fixed; without pixel_um cannot choose "
                "PYTHON1300(4.8um) vs SC130GS(4.0um); both valid platform options",
            )
            n += 1
            print(f"fixed {m}: dual PYTHON1300/SC130GS + res")
            continue

        # --- AE3139*-NOPOE: EV76C560 (user platform claim), was wrong IMX426 ---
        if m in ("AE3139CG010-NOPOE", "AE3139MG010-NOPOE"):
            apply(
                r,
                {
                    "sensor": "EV76C560",
                    "res_w": 1280,
                    "res_h": 1024,
                    "res_text": "1280x1024",
                    "pixel_um": 5.3,
                    "mp": 1.31,
                    "shutter": "Global",
                    "optical_format": '1/1.8"',
                    # NOPOE = no PoE; same optics/sensor as PoE sibling class
                    "interface": "GigE Vision",
                    "fps": 92.0,  # match AE3139*010 siblings GigE class if unset
                },
                "platform_3139_EV76C560_user_plus_nopoe_struct_only",
                "high",
            )
            note(
                r,
                "NOPOE=PoE circuit removed only; sensor not IMX426 (0.5MP). "
                "Sibling AE3139*010 currently tagged PYTHON1300@4.8 — "
                "EV76C560 is 5.3um; revisit if official sheet says PYTHON",
            )
            n += 1
            print(f"fixed {m}: EV76C560 + res")
            continue

        # --- AB5508*102: PYTHON5000 geometry fill ---
        if m.startswith("AB5508") and "102" in m:
            apply(
                r,
                {
                    "sensor": "PYTHON5000",
                    "res_w": 2592,
                    "res_h": 2048,
                    "res_text": "2592x2048",
                    "pixel_um": 4.8,
                    "mp": 5.31,
                    "shutter": "Global",
                    "optical_format": '1"',
                },
                "platform_5508_board_PYTHON5000_params",
                "high",
            )
            note(
                r,
                "AB5508 board = PYTHON5000 2592x2048@4.8 1\"; "
                "distinct from AH/AE5508 IMX264 2448x2048@3.45",
            )
            n += 1
            print(f"fixed {m}: PYTHON5000 geometry")
            continue

    # Annotate 3138 family confidence policy without rewriting confirmed 4.0 SC130GS
    for r in rows:
        m = r.get("model") or ""
        if "3138" not in m:
            continue
        sens = (r.get("sensor") or "").upper().replace(" ", "")
        px = r.get("pixel_um")
        if sens == "SC130GS" and px is not None and abs(float(px) - 4.0) < 0.05:
            # confirmed SC130GS by pixel fingerprint / A3138 datasheet SS
            if r.get("sensor_confidence") != "high":
                r["sensor_confidence"] = "high"
            if not r.get("sensor_source"):
                r["sensor_source"] = "pixel_4.0_or_datasheet_SS"
                r["_sensor_source"] = r["sensor_source"]
            rem = r.get("remark") or ""
            if "3138_policy" not in rem:
                note(
                    r,
                    "3138_policy: pixel_um=4.0 → SC130GS (not PYTHON1300@4.8); "
                    "A3138 official datasheet Sensor=SS",
                )
        elif sens == "PYTHON1300" and px is not None and abs(float(px) - 4.8) < 0.05:
            if r.get("sensor_confidence") != "high":
                r["sensor_confidence"] = "high"
            rem = r.get("remark") or ""
            if "3138_policy" not in rem and "3139" not in m:
                note(
                    r,
                    "3138_policy: pixel_um=4.8 → PYTHON1300 (not SC130GS@4.0)",
                )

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
    print(f"[done] fixed={n} wrote {PATH}")


if __name__ == "__main__":
    main()
