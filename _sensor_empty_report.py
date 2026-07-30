"""Report cameras missing sensor / chip PN."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "scrapers/storage/clean/ALL_cameras_list.json"
OUT = Path(__file__).resolve().parent / "scrapers/storage/clean/sensor_empty_list.csv"

BAD = {
    "",
    "-",
    "—",
    "n/a",
    "na",
    "null",
    "none",
    "cmos",
    "ccd",
    "sensor",
    "unknown",
    "定制",
    "custom",
    "n/a",
}


def empty_sensor(v) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    if not s:
        return True
    low = s.lower()
    if low in BAD:
        return True
    # pure Chinese generic labels
    if re.fullmatch(r"[\u4e00-\u9fff\s/（）()·\-]+", s) and not re.search(
        r"IMX|GMAX|PYTHON|GSPRINT|GL\d|CMV|KAI", s, re.I
    ):
        if any(x in s for x in ("定制", "增强", "增强型", "制冷", "科学")):
            return True
        if s in {"黑白", "彩色", "传感器"}:
            return True
    # "Teledyne e2v CCD" without PN — treat as weak/missing chip
    if re.fullmatch(r"(teledyne\s*)?(e2v\s*)?ccd", low):
        return True
    if re.fullmatch(r"(intensified\s*)?ccd", low):
        return True
    if low in {"emccd", "scmos", "ingaas"}:
        return True
    return False


def is_ls(r: dict) -> bool:
    st = r.get("scan_type") or ""
    return st in ("line-scan", "TDI") or r.get("class_primary") == "linescan"


def main() -> None:
    d = json.loads(DATA.read_text(encoding="utf-8"))
    miss = [r for r in d if empty_sensor(r.get("sensor"))]
    have = len(d) - len(miss)
    ls = [r for r in miss if is_ls(r)]
    area = [r for r in miss if not is_ls(r)]

    print(f"total: {len(d)}")
    print(f"has chip/sensor: {have} ({100 * have / len(d):.1f}%)")
    print(f"missing chip: {len(miss)} ({100 * len(miss) / len(d):.1f}%)")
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

    # sensor raw leftovers
    print("\n=== top raw sensor strings among missing ===")
    for k, n in Counter(str(r.get("sensor") or "(empty)") for r in miss).most_common(20):
        print(f"{n:5d}  {k[:60]}")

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

    print("\n=== non-ls samples (first 4 per top brand) ===")
    by: dict[str, list] = {}
    for r in area:
        b = r.get("brand") or r.get("brand_key") or "?"
        by.setdefault(b, []).append(r)
    for b, items in sorted(by.items(), key=lambda x: -len(x[1]))[:18]:
        print(f"\n{b} ({len(items)})")
        for r in sorted(items, key=lambda x: x.get("model") or "")[:4]:
            print(
                f"  {(r.get('model') or '')[:46]:46s}  "
                f"res={r.get('res') or '-'}  sensor={r.get('sensor') or '(empty)'}"
            )


if __name__ == "__main__":
    main()
