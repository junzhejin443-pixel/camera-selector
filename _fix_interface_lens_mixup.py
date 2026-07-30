"""Clear lens-mount text misfiled into interface; restore real data link.

MindVision pages put 'C/CS接口,提供转接环' into the interface field.
Infer GigE/USB3/10GigE from model prefix and keep lens in lens_mount.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from scrapers.lib.normalize import (
    is_lens_mount_misfiled_as_interface,
    normalize_interface,
    normalize_lens_mount,
)

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"


def infer_iface_from_model(model: str, brand_hint: str = "") -> str | None:
    m = (model or "").upper().replace(" ", "")
    # MindVision / common Chinese prefixes
    if re.search(r"XGC|XG-|10G|10GIG", m):
        return "10GigE"
    if re.search(r"CXP|COAX", m):
        return "CXP6"
    if re.search(r"(^|[-_])CL([-_]|$)|CAMERALINK", m):
        return "CL"
    if re.search(r"SUA|SUF|USB3|U3", m):
        return "USB3"
    if re.search(r"USB2|U2", m):
        return "USB2"
    if re.search(r"(^|[-_])GE|GIGE|GED|GEF|GEC|GEG", m):
        return "GigE"
    # series in model middle: MV-GE1000
    if re.search(r"-GE\d|-GE[A-Z]", m):
        return "GigE"
    if re.search(r"-SU", m):
        return "USB3"
    return None


def write_csv(path: Path, rows: list[dict]) -> None:
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def process_file(path: Path) -> int:
    if not path.exists():
        return 0
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        raw_if = r.get("interface")
        if not is_lens_mount_misfiled_as_interface(raw_if):
            continue
        # rescue mount into lens_mount if empty or weaker
        mount_from_if = normalize_lens_mount(str(raw_if))
        cur_mount = (r.get("lens_mount") or "").strip()
        if mount_from_if and not cur_mount:
            r["lens_mount"] = mount_from_if
        elif mount_from_if and cur_mount:
            # keep existing; optionally merge CS preference from "C/CS"
            pass

        inferred = infer_iface_from_model(
            str(r.get("model") or ""), str(r.get("brand") or "")
        )
        # also try series field
        if not inferred:
            inferred = infer_iface_from_model(str(r.get("series") or ""))

        old = raw_if
        r["interface"] = inferred  # may be None
        prev = r.get("remark") or ""
        tag = (
            f"iface_fix: lens-text {old!r} cleared; "
            f"interface -> {inferred!r}; mount kept/set {r.get('lens_mount')!r}"
        )
        if "iface_fix" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"  {path.name} {r.get('model')}: {old!r} -> iface={inferred!r} mount={r.get('lens_mount')!r}")
    if n:
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        write_csv(path, rows)
    return n


def main() -> None:
    total = 0
    for path in sorted(CLEAN.glob("*_cameras.json")):
        if path.name.startswith("ALL"):
            continue
        total += process_file(path)
    print(f"[done] fixed={total}")


if __name__ == "__main__":
    main()
