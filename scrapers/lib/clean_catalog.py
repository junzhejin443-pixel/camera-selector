"""
Post-scrape data cleaning for camera-selector clean JSON.

Actions:
  1. touptek — drop non-model rows (spec table headers as model)
  2. hikrobot — remove area rows that already exist in linescan file
  3. all brand camera JSON — normalize interface field
  4. Phase A: shutter / color / brand / pixel_um standardization

Usage:
  python -m scrapers.lib.clean_catalog
  python -m scrapers.lib.clean_catalog --dry-run
  python -m scrapers.lib.clean_catalog --skip-iface
  python -m scrapers.lib.clean_catalog --skip-fields
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
CLEAN = _ROOT / "storage" / "clean"
BACKUP = _ROOT / "storage" / "clean" / "_backup_before_clean"

from scrapers.lib.normalize import (  # noqa: E402
    normalize_brand_display,
    normalize_color,
    normalize_interface,
    normalize_lens_mount,
    normalize_shutter,
    sanitize_pixel_um,
)

# Pure Chinese / field-label models scraped as products on ToupTek pages
TOUPTEK_BAD_MODELS = {
    "供电",
    "像素尺寸",
    "光学系统",
    "分辨率",
    "存储功能",
    "尺寸",
    "工作湿度",
    "工作距离",
    "快门类型",
    "接口类型",
    "文件格式",
    "物理参数",
    "环境要求",
    "视野范围",
    "输出性能",
    "重量",
}

TOUPTEK_FIELD_RE = re.compile(
    r"^(供电|像素|分辨率|尺寸|接口|帧率|传感器|参数|规格|说明|重量|湿度|距离|快门|文件格式|"
    r"光学系统|存储功能|物理参数|环境要求|视野范围|输出性能)$"
)


def model_key(model: str | None) -> str:
    s = re.sub(r"\s+", "", (model or "").upper())
    s = s.replace("（", "(").replace("）", ")")
    # unify common variant noise for matching
    s = re.sub(r"\(V2\.0\)", "(V2.0)", s)
    s = re.sub(r"V2\.0", "V2.0", s)
    return s


def load_json(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def save_json(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def save_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def backup_file(path: Path) -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    dest = BACKUP / path.name
    if not dest.exists():
        shutil.copy2(path, dest)


def is_touptek_junk(model: str | None) -> bool:
    m = (model or "").strip()
    if not m:
        return True
    if m in TOUPTEK_BAD_MODELS:
        return True
    if TOUPTEK_FIELD_RE.match(m):
        return True
    # pure CJK field labels (no ASCII letter/digit product code)
    if re.fullmatch(r"[\u4e00-\u9fff\s/（）()\-·]+", m) and not re.search(r"[A-Za-z0-9]", m):
        return True
    return False


def clean_touptek(*, dry_run: bool) -> dict[str, Any]:
    path = CLEAN / "touptek_cameras.json"
    if not path.exists():
        return {"ok": False, "reason": "missing"}
    rows = load_json(path)
    before = len(rows)
    kept: list[dict[str, Any]] = []
    removed: list[str] = []
    for r in rows:
        m = r.get("model")
        if is_touptek_junk(m):
            removed.append(str(m))
            continue
        kept.append(r)
    report = {
        "ok": True,
        "before": before,
        "after": len(kept),
        "removed": removed,
        "removed_n": len(removed),
    }
    if dry_run:
        return report
    if removed:
        backup_file(path)
        save_json(path, kept)
        csv_path = CLEAN / "touptek_cameras.csv"
        if csv_path.exists():
            save_csv(csv_path, kept)
    return report


def clean_hikrobot_dedupe(*, dry_run: bool) -> dict[str, Any]:
    area_path = CLEAN / "hikrobot_cameras.json"
    ls_path = CLEAN / "hikrobot_linescan_cameras.json"
    if not area_path.exists() or not ls_path.exists():
        return {"ok": False, "reason": "missing hikrobot files"}
    area = load_json(area_path)
    linescan = load_json(ls_path)
    ls_keys = {model_key(r.get("model")) for r in linescan if r.get("model")}
    # also treat clear line-scan product codes as linescan even if not in ls file
    line_code = re.compile(r"^MV-CL|^MV-\d+KF|^HIK-XS|^XAL\d|^MV-CLD", re.I)

    kept: list[dict[str, Any]] = []
    moved: list[str] = []
    for r in area:
        m = r.get("model") or ""
        k = model_key(m)
        if k in ls_keys or line_code.search(m.strip()):
            moved.append(m)
            continue
        kept.append(r)
    report = {
        "ok": True,
        "area_before": len(area),
        "area_after": len(kept),
        "linescan_count": len(linescan),
        "removed_from_area": moved,
        "removed_n": len(moved),
    }
    if dry_run:
        return report
    if moved:
        backup_file(area_path)
        save_json(area_path, kept)
        csv_path = CLEAN / "hikrobot_cameras.csv"
        if csv_path.exists():
            save_csv(csv_path, kept)
    return report


def normalize_all_interfaces(*, dry_run: bool) -> dict[str, Any]:
    files = sorted(CLEAN.glob("*_cameras.json")) + sorted(
        CLEAN.glob("*_linescan_cameras.json")
    )
    changed_files = 0
    total_changed = 0
    samples: list[tuple[str, str, str]] = []
    before_iface: Counter[str] = Counter()
    after_iface: Counter[str] = Counter()

    for path in files:
        if path.name.startswith("ALL_"):
            continue
        rows = load_json(path)
        if not rows:
            continue
        file_changed = 0
        new_rows: list[dict[str, Any]] = []
        for r in rows:
            raw = r.get("interface")
            if raw is not None and str(raw).strip():
                before_iface[str(raw).strip()] += 1
            norm = normalize_interface(raw if raw is not None else None)
            if norm is not None:
                after_iface[norm] += 1
            elif raw is not None and str(raw).strip():
                after_iface[str(raw).strip()] += 1
            if norm != raw and (raw is not None or norm is not None):
                # only count when string actually changes
                if str(norm or "") != str(raw or ""):
                    file_changed += 1
                    total_changed += 1
                    if len(samples) < 25:
                        samples.append((path.name, str(raw), str(norm)))
                    r = dict(r)
                    r["interface"] = norm
            new_rows.append(r)
        if file_changed and not dry_run:
            backup_file(path)
            save_json(path, new_rows)
            csv_path = path.with_suffix(".csv")
            if csv_path.exists():
                save_csv(csv_path, new_rows)
            changed_files += 1
        elif file_changed:
            changed_files += 1

    return {
        "ok": True,
        "files_touched": changed_files,
        "fields_changed": total_changed,
        "samples": samples,
        "iface_before_top": before_iface.most_common(25),
        "iface_after_top": after_iface.most_common(25),
    }


def brand_key_from_path(path: Path) -> str:
    name = path.name
    if name.endswith("_linescan_cameras.json"):
        return name[: -len("_linescan_cameras.json")]
    if name.endswith("_cameras.json"):
        return name[: -len("_cameras.json")]
    return path.stem


def normalize_all_fields(*, dry_run: bool) -> dict[str, Any]:
    """Phase A+B: shutter / color / brand / pixel_um / lens_mount across brand JSON."""
    files = sorted(CLEAN.glob("*_cameras.json")) + sorted(
        CLEAN.glob("*_linescan_cameras.json")
    )
    stats = Counter()
    anomalies: list[dict[str, Any]] = []
    shutter_before: Counter[str] = Counter()
    shutter_after: Counter[str] = Counter()
    color_before: Counter[str] = Counter()
    color_after: Counter[str] = Counter()
    mount_before: Counter[str] = Counter()
    mount_after: Counter[str] = Counter()
    files_touched = 0

    for path in files:
        if path.name.startswith("ALL_"):
            continue
        rows = load_json(path)
        if not rows:
            continue
        bkey = brand_key_from_path(path)
        file_changed = 0
        new_rows: list[dict[str, Any]] = []
        for r in rows:
            r = dict(r)
            changed = False

            # shutter
            raw_sh = r.get("shutter")
            if raw_sh is not None and str(raw_sh).strip():
                shutter_before[str(raw_sh).strip()] += 1
            n_sh = normalize_shutter(raw_sh if raw_sh is not None else None)
            if n_sh is not None:
                shutter_after[n_sh] += 1
            if str(n_sh or "") != str(raw_sh or ""):
                r["shutter"] = n_sh
                changed = True
                stats["shutter_changed"] += 1
                if n_sh is None and raw_sh:
                    stats["shutter_cleared"] += 1

            # color (prefer color, fall back color_zh only when color empty)
            raw_c = r.get("color") or r.get("color_zh")
            if r.get("color") is not None and str(r.get("color")).strip():
                color_before[str(r.get("color")).strip()] += 1
            n_c = normalize_color(raw_c if raw_c is not None else None)
            if n_c is not None:
                color_after[n_c] += 1
            if r.get("color") is not None or n_c is not None:
                if str(n_c or "") != str(r.get("color") or ""):
                    r["color"] = n_c
                    changed = True
                    stats["color_changed"] += 1

            # brand display
            raw_b = r.get("brand")
            n_b = normalize_brand_display(raw_b, bkey)
            if n_b and str(n_b) != str(raw_b or ""):
                r["brand"] = n_b
                changed = True
                stats["brand_changed"] += 1

            # lens_mount (Phase B)
            raw_lm = r.get("lens_mount")
            if raw_lm is not None and str(raw_lm).strip():
                mount_before[str(raw_lm).strip()] += 1
            n_lm = normalize_lens_mount(raw_lm if raw_lm is not None else None)
            if n_lm is not None:
                mount_after[n_lm] += 1
            if str(n_lm or "") != str(raw_lm or ""):
                r["lens_mount"] = n_lm
                changed = True
                stats["lens_mount_changed"] += 1

            # pixel_um
            raw_px = r.get("pixel_um")
            n_px, flag = sanitize_pixel_um(raw_px)
            if flag:
                stats[flag.split(":")[0]] += 1
                if len(anomalies) < 500:
                    anomalies.append(
                        {
                            "file": path.name,
                            "model": r.get("model"),
                            "old_pixel_um": raw_px,
                            "flag": flag,
                        }
                    )
                if n_px != raw_px:
                    r["pixel_um"] = n_px
                    r["data_flag_pixel_um"] = flag
                    changed = True
                    stats["pixel_um_cleared"] += 1
            elif n_px is not None and raw_px is not None:
                try:
                    if abs(float(raw_px) - n_px) > 1e-9:
                        r["pixel_um"] = n_px
                        changed = True
                        stats["pixel_um_normalized"] += 1
                except (TypeError, ValueError):
                    r["pixel_um"] = n_px
                    changed = True

            if changed:
                file_changed += 1
            new_rows.append(r)

        if file_changed:
            files_touched += 1
            if not dry_run:
                backup_file(path)
                save_json(path, new_rows)
                csv_path = path.with_suffix(".csv")
                if csv_path.exists():
                    save_csv(csv_path, new_rows)

    # anomaly CSV
    anomaly_path = CLEAN / "pixel_um_anomalies.csv"
    if anomalies and not dry_run:
        with anomaly_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(
                f, fieldnames=["file", "model", "old_pixel_um", "flag"]
            )
            w.writeheader()
            w.writerows(anomalies)

    return {
        "ok": True,
        "files_touched": files_touched,
        "stats": dict(stats),
        "shutter_before_top": shutter_before.most_common(20),
        "shutter_after_top": shutter_after.most_common(15),
        "color_before_top": color_before.most_common(20),
        "color_after_top": color_after.most_common(15),
        "mount_before_top": mount_before.most_common(20),
        "mount_after_top": mount_after.most_common(20),
        "anomaly_samples": anomalies[:30],
        "anomaly_count": len(anomalies),
        "anomaly_csv": str(anomaly_path.name) if anomalies else None,
    }


def write_report(report: dict[str, Any]) -> Path:
    path = CLEAN / "clean_catalog_report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean camera catalog JSON")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-touptek", action="store_true")
    ap.add_argument("--skip-hikrobot", action="store_true")
    ap.add_argument("--skip-iface", action="store_true")
    ap.add_argument("--skip-fields", action="store_true", help="Skip Phase A field normalize")
    args = ap.parse_args()

    report: dict[str, Any] = {
        "date": date.today().isoformat(),
        "dry_run": args.dry_run,
    }

    if not args.skip_touptek:
        report["touptek"] = clean_touptek(dry_run=args.dry_run)
        t = report["touptek"]
        print(
            f"[touptek] {t.get('before')} → {t.get('after')}  "
            f"removed={t.get('removed_n')}  {t.get('removed')}",
            flush=True,
        )

    if not args.skip_hikrobot:
        report["hikrobot"] = clean_hikrobot_dedupe(dry_run=args.dry_run)
        h = report["hikrobot"]
        print(
            f"[hikrobot] area {h.get('area_before')} → {h.get('area_after')}  "
            f"removed_linescan_dupes={h.get('removed_n')}",
            flush=True,
        )
        if h.get("removed_n") and h.get("removed_n", 0) <= 60:
            for m in h.get("removed_from_area") or []:
                print(f"  - {m}", flush=True)

    if not args.skip_iface:
        report["interfaces"] = normalize_all_interfaces(dry_run=args.dry_run)
        i = report["interfaces"]
        print(
            f"[iface] files={i.get('files_touched')} fields_changed={i.get('fields_changed')}",
            flush=True,
        )
        print("[iface] after top:", i.get("iface_after_top")[:15], flush=True)

    if not args.skip_fields:
        report["fields"] = normalize_all_fields(dry_run=args.dry_run)
        f = report["fields"]
        print(
            f"[fields] files={f.get('files_touched')} stats={f.get('stats')}",
            flush=True,
        )
        print("[fields] shutter after:", f.get("shutter_after_top"), flush=True)
        print("[fields] color after:", f.get("color_after_top"), flush=True)
        print("[fields] mount after:", f.get("mount_after_top"), flush=True)
        print(
            f"[fields] pixel anomalies={f.get('anomaly_count')} → {f.get('anomaly_csv')}",
            flush=True,
        )

    rp = write_report(report)
    print(f"[report] {rp}", flush=True)
    if args.dry_run:
        print("[dry-run] no files written", flush=True)


if __name__ == "__main__":
    main()
