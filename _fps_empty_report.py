"""Report cameras still without displayable frame rate (fps and fps_est both empty)."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "scrapers" / "storage" / "clean" / "ALL_cameras_list.json"
OUT = ROOT / "scrapers" / "storage" / "clean" / "fps_empty_list.csv"


def empty_num(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) <= 0
    except (TypeError, ValueError):
        return True


def is_linescan(r: dict) -> bool:
    st = r.get("scan_type") or ""
    return st in ("line-scan", "TDI") or r.get("class_primary") == "linescan"


def has_display_fps(r: dict) -> bool:
    return not empty_num(r.get("fps")) or not empty_num(r.get("fps_est"))


def main() -> None:
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    no_disp = [r for r in rows if not has_display_fps(r)]
    ls = [r for r in no_disp if is_linescan(r)]
    area = [r for r in no_disp if not is_linescan(r)]
    real_empty = [r for r in rows if empty_num(r.get("fps"))]
    est_only = [
        r
        for r in rows
        if empty_num(r.get("fps")) and not empty_num(r.get("fps_est"))
    ]

    print(f"total: {len(rows)}")
    print(f"no display fps (fps+fps_est empty): {len(no_disp)} ({100*len(no_disp)/len(rows):.1f}%)")
    print(f"  linescan/TDI: {len(ls)}  (have line_rate: {sum(1 for r in ls if r.get('line_rate_khz'))})")
    print(f"  non-linescan: {len(area)}")
    print(f"real fps empty: {len(real_empty)}  of which est-only (UI still shows): {len(est_only)}")

    print("\n=== by class (no display) ===")
    for k, n in Counter(
        r.get("class_primary_zh") or r.get("class_primary") for r in no_disp
    ).most_common():
        print(f"{n:5d}  {k}")

    print("\n=== by brand (no display, all) ===")
    for k, n in Counter(r.get("brand") or r.get("brand_key") for r in no_disp).most_common():
        print(f"{n:5d}  {k}")

    print("\n=== by brand (no display, non-linescan) ===")
    for k, n in Counter(r.get("brand") or r.get("brand_key") for r in area).most_common():
        print(f"{n:5d}  {k}")

    fields = [
        "brand",
        "model",
        "series",
        "class_primary_zh",
        "scan_type",
        "res",
        "mp",
        "fps",
        "fps_est",
        "line_rate_khz",
        "interface",
        "sensor",
        "source_file",
    ]
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in sorted(
            no_disp, key=lambda x: (x.get("brand") or "", x.get("model") or "")
        ):
            w.writerow({k: r.get(k) for k in fields})
    print(f"\n[out] {OUT} ({len(no_disp)} rows)")

    print("\n=== non-linescan samples by brand (first 5) ===")
    by_b: dict[str, list] = {}
    for r in area:
        b = r.get("brand") or r.get("brand_key") or "?"
        by_b.setdefault(b, []).append(r)
    for b, items in sorted(by_b.items(), key=lambda x: -len(x[1])):
        print(f"\n{b} ({len(items)})")
        for r in sorted(items, key=lambda x: x.get("model") or "")[:5]:
            m = (r.get("model") or "")[:50]
            print(f"  {m:50s}  {r.get('sensor') or '-'}  {r.get('interface') or '-'}")


if __name__ == "__main__":
    main()
