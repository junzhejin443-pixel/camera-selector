"""Audit: camera parameters vs assigned chip parameters in sensor library.

Finds cases where a camera's sensor PN points to a chip whose datasheet/library
specs (res / pixel / mp) disagree with the camera row.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
OUT_DIR = CLEAN
ALL_CAMS = CLEAN / "ALL_cameras_list.json"


def norm_key(s: str | None) -> str:
    if not s:
        return ""
    t = str(s).strip().upper()
    t = re.sub(r"^(SONY|ONSEMI|GPIXEL|AMS/?CMOSIS|TELEDYNE\s*E2V|TELEDYNE)\s+", "", t)
    t = t.replace(" ", "").replace("_", "").replace("－", "-")
    # unify KLI-2113 / KLI2113
    t = re.sub(r"^(KLI|KAI|CMV|IMX|ISX|AR|MT9|NOIP|GMAX|GSENSE|GSPRINT|GLT|GL|EV2S|EV76|XGS|PYTHON)-?", r"\1", t)
    return t


def fnum(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v).replace(",", ""))
        return float(m.group(0)) if m else None


def load_chip_catalog() -> dict[str, dict[str, Any]]:
    """Merge sensor_library + brand *sensors*.json + gpixel/brigates linescan.

    Prefer datasheet-like sources over reverse-index-from-cameras when both exist.
    """
    chips: dict[str, dict[str, Any]] = {}

    def absorb(row: dict[str, Any], source: str, priority: int) -> None:
        name = row.get("sensor") or row.get("model") or row.get("sensor_key")
        if not name or not str(name).strip():
            return
        # skip brand-as-sensor junk
        junk = {
            "TELEDYNEDALSA",
            "DALSA",
            "BASLER",
            "UNKNOWN",
            "CUSTOM",
            "定制",
            "SONYICX",
            "ICX",
        }
        k = norm_key(str(name))
        if not k or k in junk:
            return
        # require some numeric identity
        rw = fnum(row.get("res_w"))
        rh = fnum(row.get("res_h"))
        px = fnum(row.get("pixel_um") or row.get("pixel_size_um"))
        if rw is None and px is None:
            return

        entry = {
            "sensor": str(name).strip(),
            "sensor_key": k,
            "chip_vendor": row.get("chip_vendor")
            or row.get("chip_vendor_guess")
            or row.get("brand_en")
            or row.get("brand"),
            "res_w": rw,
            "res_h": rh,
            "pixel_um": px,
            "mp": fnum(row.get("mp")),
            "optical_format": row.get("optical_format"),
            "shutter": row.get("shutter"),
            "source": source,
            "priority": priority,
            "raw": row,
        }
        prev = chips.get(k)
        if prev is None or priority > prev.get("priority", 0):
            chips[k] = entry
        else:
            # fill missing fields from lower-priority
            for fld in ("res_w", "res_h", "pixel_um", "mp", "optical_format", "shutter"):
                if prev.get(fld) is None and entry.get(fld) is not None:
                    prev[fld] = entry[fld]

    # 1) official-ish sensor catalogs (high priority)
    for fname, prio in [
        ("sensor_library.json", 100),
        ("gpixel_linescan_sensors.json", 90),
        ("brigates_linescan_sensors.json", 90),
        ("basler_linescan_sensors.json", 80),
        ("jai_linescan_sensors.json", 80),
        ("vieworks_linescan_sensors.json", 80),
        ("bopixel_linescan_sensors.json", 80),
    ]:
        path = CLEAN / fname
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data if isinstance(data, list) else list(data.values())
        for r in rows:
            absorb(r, fname, prio)

    # 2) brand sensor reverse indices (lower priority)
    for path in sorted(CLEAN.glob("*_sensors.json")):
        if path.name in {
            "sensor_library.json",
            "gpixel_linescan_sensors.json",
            "brigates_linescan_sensors.json",
        }:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rows = data if isinstance(data, list) else []
        for r in rows:
            absorb(r, path.name, 40)

    return chips


def is_linescan_cam(cam: dict) -> bool:
    st = (cam.get("scan_type") or "").lower()
    cp = (cam.get("class_primary") or "").lower()
    if "line" in st or cp == "linescan" or "tdi" in st:
        return True
    rh = fnum(cam.get("res_h"))
    # heuristic: very short height
    if rh is not None and rh <= 32 and fnum(cam.get("res_w")) and fnum(cam.get("res_w")) >= 512:
        if cam.get("line_rate_khz") is not None:
            return True
    return False


def compare(cam: dict, chip: dict) -> list[dict[str, Any]]:
    """Return list of mismatch records (empty if OK / not comparable)."""
    issues: list[dict[str, Any]] = []
    cw, ch = fnum(cam.get("res_w")), fnum(cam.get("res_h"))
    cpx = fnum(cam.get("pixel_um"))
    cmp_ = fnum(cam.get("mp"))
    sw, sh = chip.get("res_w"), chip.get("res_h")
    spx = chip.get("pixel_um")
    smp = chip.get("mp")
    linescan = is_linescan_cam(cam)

    def base(**extra):
        return {
            "brand": cam.get("brand") or cam.get("brand_key"),
            "model": cam.get("model"),
            "scan_type": cam.get("scan_type") or cam.get("class_primary"),
            "cam_sensor": cam.get("sensor"),
            "chip_sensor": chip.get("sensor"),
            "chip_source": chip.get("source"),
            "cam_res": f"{int(cw) if cw else '?'}x{int(ch) if ch else '?'}",
            "chip_res": f"{int(sw) if sw else '?'}x{int(sh) if sh else '?'}",
            "cam_pixel_um": cpx,
            "chip_pixel_um": spx,
            "cam_mp": cmp_,
            "chip_mp": smp,
            **extra,
        }

    # --- resolution width ---
    if cw is not None and sw is not None:
        # allow small optical cropping / marketing vs active (e.g. 8320 vs 8192, 16416 vs 16384)
        rel = abs(cw - sw) / max(sw, 1)
        abs_d = abs(cw - sw)
        # linescan: also allow half-res (binning / 2x mode) and dual-array 2K from 4K chip
        ok = abs_d <= 32 or rel <= 0.02
        if linescan:
            # multi-tap / ROI / dual-pixel array modes
            if sw >= cw and (sw % max(int(cw), 1) == 0 or abs(sw / cw - 2) < 0.05 or abs(sw / cw - 0.5) < 0.05):
                ok = True
            if abs(sw - cw) in (128, 144, 160, 192, 256):  # common effective-pixel deltas
                ok = True
        if not ok and not (linescan and cw in (2048, 4096) and sw == 4096 and chip.get("sensor_key", "").startswith("GL3504")):
            # GL3504 special: 2K@7um or 4K@3.5um modes
            if not (norm_key(chip.get("sensor")) == "GL3504" and cw in (2048, 4096)):
                issues.append(
                    base(
                        field="res_w",
                        cam_val=cw,
                        chip_val=sw,
                        severity="high",
                        note=f"水平分辨率不符: 相机{cw} vs 芯片{sw}",
                    )
                )

    # --- resolution height ---
    if ch is not None and sh is not None:
        if linescan:
            # multi-line / TDI: camera lines should be <= chip max lines (or equal modes)
            # chip may list max stages (256) while cam uses 1–16
            if ch > sh * 1.05 + 1:
                # unless chip listed as single-line but cam is multi (library incomplete)
                if sh <= 2 and ch <= 16:
                    issues.append(
                        base(
                            field="res_h",
                            cam_val=ch,
                            chip_val=sh,
                            severity="medium",
                            note=f"线阵行数: 相机{ch}行 > 芯片库{sh}行（库可能只记主模式）",
                        )
                    )
                elif sh >= 64 and ch >= 64 and abs(ch - sh) / sh > 0.1:
                    issues.append(
                        base(
                            field="res_h",
                            cam_val=ch,
                            chip_val=sh,
                            severity="high",
                            note=f"TDI级数/行数不符: 相机{ch} vs 芯片{sh}",
                        )
                    )
                else:
                    issues.append(
                        base(
                            field="res_h",
                            cam_val=ch,
                            chip_val=sh,
                            severity="high",
                            note=f"线阵行数超出芯片: 相机{ch} > 芯片{sh}",
                        )
                    )
        else:
            # area scan: heights should match closely (ROI exceptions common — flag medium if far)
            if abs(ch - sh) > 32 and abs(ch - sh) / max(sh, 1) > 0.03:
                # allow 1/2 vertical binning-ish only if half
                if not (abs(ch * 2 - sh) <= 32 or abs(ch - sh * 2) <= 32):
                    issues.append(
                        base(
                            field="res_h",
                            cam_val=ch,
                            chip_val=sh,
                            severity="high",
                            note=f"垂直分辨率不符: 相机{ch} vs 芯片{sh}",
                        )
                    )

    # --- pixel size ---
    if cpx is not None and spx is not None:
        # GL3504 has dual 3.5 and 7 um arrays — both OK
        if norm_key(chip.get("sensor")) == "GL3504" and cpx in (3.5, 7.0):
            pass
        elif abs(cpx - spx) > 0.15 and abs(cpx - spx) / max(spx, 0.01) > 0.08:
            # binning 2x pixel effective
            if abs(cpx - spx * 2) <= 0.2 or abs(cpx * 2 - spx) <= 0.2:
                issues.append(
                    base(
                        field="pixel_um",
                        cam_val=cpx,
                        chip_val=spx,
                        severity="low",
                        note=f"像元疑似合并/模式差: 相机{cpx} vs 芯片{spx}",
                    )
                )
            else:
                issues.append(
                    base(
                        field="pixel_um",
                        cam_val=cpx,
                        chip_val=spx,
                        severity="high",
                        note=f"像元尺寸不符: 相机{cpx}μm vs 芯片{spx}μm",
                    )
                )

    # --- MP (area mainly) ---
    if not linescan and cmp_ is not None and smp is not None:
        if abs(cmp_ - smp) > 0.35 and abs(cmp_ - smp) / max(smp, 0.01) > 0.12:
            issues.append(
                base(
                    field="mp",
                    cam_val=cmp_,
                    chip_val=smp,
                    severity="medium",
                    note=f"MP不符: 相机{cmp_} vs 芯片{smp}",
                )
            )

    return issues


def main() -> None:
    chips = load_chip_catalog()
    cams = json.loads(ALL_CAMS.read_text(encoding="utf-8"))
    print(f"cameras={len(cams)} chips_indexed={len(chips)}")

    mismatches: list[dict[str, Any]] = []
    missing_chip: list[dict[str, Any]] = []
    no_sensor = 0
    matched = 0
    invalid_sensor_name: list[dict[str, Any]] = []

    invalid_names = re.compile(
        r"^(Teledyne\s*DALSA|DALSA|Basler|Unknown|定制|Sony\s*ICX|ICX|Custom)$",
        re.I,
    )

    for cam in cams:
        sens = (cam.get("sensor") or "").strip()
        if not sens:
            no_sensor += 1
            continue
        if invalid_names.match(sens) or sens.upper() in {"TELEDYNE DALSA", "SONY ICX"}:
            invalid_sensor_name.append(
                {
                    "brand": cam.get("brand") or cam.get("brand_key"),
                    "model": cam.get("model"),
                    "scan_type": cam.get("scan_type") or cam.get("class_primary"),
                    "cam_sensor": sens,
                    "field": "sensor_name",
                    "severity": "high",
                    "note": f"非法/品牌占位芯片名: {sens}",
                    "cam_res": f"{cam.get('res_w')}x{cam.get('res_h')}",
                    "cam_pixel_um": cam.get("pixel_um"),
                }
            )
            continue

        k = norm_key(sens)
        chip = chips.get(k)
        # try softer match: strip trailing letters only (avoid GLT5009→GLT5009BSI)
        if not chip:
            k2 = re.sub(r"[A-Z]$", "", k)
            chip = chips.get(k2)
        if not chip:
            # partial: chip key equals sensor or sensor is prefix of chip with separator
            # e.g. IMX250 matches IMX250A; do NOT match GLT5009 → GLT5009BSI via startswith alone
            for ck, cv in chips.items():
                if len(ck) < 5:
                    continue
                if k == ck:
                    chip = cv
                    break
                if ck.startswith(k) and len(ck) > len(k) and ck[len(k)] in "-_":
                    chip = cv
                    break
                if k.startswith(ck) and len(k) > len(ck) and k[len(ck)] in "-_":
                    chip = cv
                    break

        if not chip:
            missing_chip.append(
                {
                    "brand": cam.get("brand") or cam.get("brand_key"),
                    "model": cam.get("model"),
                    "scan_type": cam.get("scan_type") or cam.get("class_primary"),
                    "cam_sensor": sens,
                    "field": "chip_missing",
                    "severity": "medium",
                    "note": "芯片库无该 PN，无法核对参数",
                    "cam_res": f"{cam.get('res_w')}x{cam.get('res_h')}",
                    "cam_pixel_um": cam.get("pixel_um"),
                }
            )
            continue

        matched += 1
        mismatches.extend(compare(cam, chip))

    # dedupe same cam+field
    seen = set()
    uniq = []
    for m in mismatches:
        key = (m.get("brand"), m.get("model"), m.get("field"), m.get("note"))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(m)
    mismatches = uniq

    high = [m for m in mismatches if m.get("severity") == "high"]
    med = [m for m in mismatches if m.get("severity") == "medium"]
    low = [m for m in mismatches if m.get("severity") == "low"]

    # aggregate by chip
    by_chip = Counter(m.get("cam_sensor") for m in high)
    by_brand = Counter(m.get("brand") for m in high)
    by_field = Counter(m.get("field") for m in mismatches)

    report = {
        "summary": {
            "cameras_total": len(cams),
            "no_sensor": no_sensor,
            "invalid_sensor_name": len(invalid_sensor_name),
            "chip_not_in_library": len(missing_chip),
            "cameras_matched_to_chip": matched,
            "param_mismatches": len(mismatches),
            "high": len(high),
            "medium": len(med),
            "low": len(low),
            "chips_indexed": len(chips),
        },
        "high_mismatches": high,
        "medium_mismatches": med,
        "low_mismatches": low,
        "invalid_sensor_names_sample": invalid_sensor_name[:200],
        "invalid_sensor_name_count_by_value": dict(
            Counter(x["cam_sensor"] for x in invalid_sensor_name).most_common(30)
        ),
        "missing_chip_top_sensors": dict(
            Counter(x["cam_sensor"] for x in missing_chip).most_common(40)
        ),
        "high_by_chip": dict(by_chip.most_common(40)),
        "high_by_brand": dict(by_brand.most_common(40)),
        "mismatch_by_field": dict(by_field),
    }

    out_json = OUT_DIR / "cam_vs_chip_mismatches.json"
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # flat CSV of all param mismatches + invalid names
    flat = high + med + low + [
        {**x, "chip_sensor": None, "chip_res": None, "chip_pixel_um": None, "chip_mp": None, "cam_val": x.get("cam_sensor"), "chip_val": None}
        for x in invalid_sensor_name
    ]
    # don't flood CSV with all missing chips — only high param + invalid
    out_csv = OUT_DIR / "cam_vs_chip_mismatches.csv"
    if flat:
        keys = [
            "severity",
            "field",
            "brand",
            "model",
            "scan_type",
            "cam_sensor",
            "chip_sensor",
            "cam_res",
            "chip_res",
            "cam_pixel_um",
            "chip_pixel_um",
            "cam_mp",
            "chip_mp",
            "cam_val",
            "chip_val",
            "note",
            "chip_source",
        ]
        with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(flat)

    # markdown summary
    md = []
    md.append("# 相机参数 vs 芯片库参数 差异报告\n")
    md.append(f"生成自 `ALL_cameras_list.json` + `sensor_library` / 各品牌 sensors / Gpixel线阵库\n")
    s = report["summary"]
    md.append("## 汇总\n")
    md.append(f"| 项 | 数量 |")
    md.append(f"|----|------|")
    for k, v in s.items():
        md.append(f"| {k} | {v} |")
    md.append("\n## 非法芯片名（品牌占位，非 PN）\n")
    for k, v in report["invalid_sensor_name_count_by_value"].items():
        md.append(f"- `{k}`: **{v}** 台")
    md.append("\n## 高严重度参数不符 TOP 芯片\n")
    for k, v in list(report["high_by_chip"].items())[:25]:
        md.append(f"- `{k}`: {v} 条")
    md.append("\n## 高严重度 TOP 品牌\n")
    for k, v in list(report["high_by_brand"].items())[:20]:
        md.append(f"- {k}: {v}")
    md.append("\n## 高严重度样例（最多 80 条）\n")
    md.append("| 品牌 | 型号 | 芯片 | 字段 | 相机 | 芯片库 | 说明 |")
    md.append("|------|------|------|------|------|--------|------|")
    for m in high[:80]:
        md.append(
            f"| {m.get('brand')} | {m.get('model')} | {m.get('cam_sensor')} | {m.get('field')} "
            f"| {m.get('cam_val')} | {m.get('chip_val')} | {m.get('note')} |"
        )
    md.append("\n## 芯片库缺失 PN（出现最多）\n")
    for k, v in list(report["missing_chip_top_sensors"].items())[:30]:
        md.append(f"- `{k}`: {v} 台相机引用但库中无参数")
    md.append(f"\n完整 JSON: `{out_json.name}`  \nCSV: `{out_csv.name}`\n")

    out_md = OUT_DIR / "cam_vs_chip_mismatches.md"
    out_md.write_text("\n".join(md), encoding="utf-8")

    print(json.dumps(s, ensure_ascii=False, indent=2))
    print("invalid names:", report["invalid_sensor_name_count_by_value"])
    print("high by field:", Counter(m["field"] for m in high).most_common())
    print("wrote", out_md)
    print("wrote", out_csv)
    print("HIGH samples:")
    for m in high[:25]:
        print(
            f"  [{m['severity']}] {m.get('brand')} {m.get('model')} | {m.get('cam_sensor')} | "
            f"{m.get('field')} cam={m.get('cam_val')} chip={m.get('chip_val')} | {m.get('note')}"
        )


if __name__ == "__main__":
    main()
