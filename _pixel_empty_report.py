"""Report cameras missing pixel_um."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "scrapers/storage/clean/ALL_cameras_list.json"
OUT = Path(__file__).resolve().parent / "scrapers/storage/clean/pixel_um_empty_list.csv"


def empty_px(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) <= 0
    except (TypeError, ValueError):
        return True


def is_ls(r: dict) -> bool:
    st = r.get("scan_type") or ""
    return st in ("line-scan", "TDI") or r.get("class_primary") == "linescan"


def main() -> None:
    d = json.loads(DATA.read_text(encoding="utf-8"))
    miss = [r for r in d if empty_px(r.get("pixel_um"))]
    have = len(d) - len(miss)
    ls = [r for r in miss if is_ls(r)]
    area = [r for r in miss if not is_ls(r)]

    print(f"total: {len(d)}")
    print(f"has pixel_um: {have} ({100 * have / len(d):.1f}%)")
    print(f"missing pixel_um: {len(miss)} ({100 * len(miss) / len(d):.1f}%)")
    print(f"  linescan/TDI: {len(ls)}")
    print(f"  non-linescan: {len(area)}")

    print("\n=== by class (missing) ===")
    for k, n in Counter(
        r.get("class_primary_zh") or r.get("class_primary") for r in miss
    ).most_common():
        print(f"{n:5d}  {k}")

    print("\n=== by brand (missing, all) ===")
    for k, n in Counter(r.get("brand") or r.get("brand_key") for r in miss).most_common():
        print(f"{n:5d}  {k}")

    print("\n=== by brand (missing, non-linescan) ===")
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
        "pixel_um",
        "sensor",
        "interface",
        "source_file",
    ]
    with OUT.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in sorted(
            miss, key=lambda x: (x.get("brand") or "", x.get("model") or "")
        ):
            w.writerow({k: r.get(k) for k in fields})
    print(f"\n[out] {OUT} ({len(miss)} rows)")

    print("\n=== non-ls samples (first 4 per brand, top brands) ===")
    by: dict[str, list] = {}
    for r in area:
        b = r.get("brand") or r.get("brand_key") or "?"
        by.setdefault(b, []).append(r)
    for b, items in sorted(by.items(), key=lambda x: -len(x[1]))[:15]:
        print(f"\n{b} ({len(items)})")
        for r in sorted(items, key=lambda x: x.get("model") or "")[:4]:
            print(
                f"  {(r.get('model') or '')[:46]:46s}  "
                f"sensor={r.get('sensor') or '-'}  res={r.get('res') or '-'}"
            )


if __name__ == "__main__":
    main()
