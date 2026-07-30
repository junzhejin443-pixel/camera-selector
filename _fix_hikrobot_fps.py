"""Fix Hikrobot fps gaps + remove garbled v2 list stubs.

1) MV-CT020G-60GM01-MAX-16L-WBC: official 177.3 fps (same as MAX sibling)
2) MV-CIS-330mm package in area file: copy line_rate from linescan twin
3) hikrobot_v2_cameras.json: 5 mojibake category stubs (40万像素网口三代…) → clear file
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
AREA = CLEAN / "hikrobot_cameras.json"
V2 = CLEAN / "hikrobot_v2_cameras.json"
LINE = CLEAN / "hikrobot_linescan_cameras.json"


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


def main() -> None:
    rows = json.loads(AREA.read_text(encoding="utf-8"))
    n = 0

    # linescan twin for CIS package
    line_rows = json.loads(LINE.read_text(encoding="utf-8")) if LINE.exists() else []
    cis_line = next(
        (r for r in line_rows if (r.get("model") or "").startswith("MV-CIS-330mm-18-91F2M") and "/" not in (r.get("model") or "")),
        None,
    )

    for r in rows:
        m = r.get("model") or ""

        if m == "MV-CT020G-60GM01-MAX-16L-WBC":
            old = r.get("fps")
            r["fps"] = 177.3
            r["fps_text"] = "177.3 fps @ 1624x1240 (official product list)"
            r["data_source_fps"] = "official_hikrobot_ct_product_list"
            prev = r.get("remark") or ""
            note = (
                f"fps_fill: {old} -> 177.3; "
                "official list same as MV-CT020G-60GM01-MAX 177.3 fps GigE"
            )
            if "fps_fill" not in prev:
                r["remark"] = f"{prev} | {note}".strip(" |")
            n += 1
            print(f"fps {m}: {old} -> 177.3")

        elif m.startswith("MV-CIS-330mm-18-91F2M") and cis_line:
            # misfiled area row is a CIS linescan kit; attach line rate
            lr = cis_line.get("line_rate_khz")
            if lr and not r.get("line_rate_khz"):
                r["line_rate_khz"] = lr
                r["scan_type"] = "line-scan"
                prev = r.get("remark") or ""
                note = f"fps_fill: copied line_rate_khz={lr} from linescan twin; kit package not area fps"
                if "line_rate_from_twin" not in prev:
                    r["remark"] = f"{prev} | {note}".strip(" |")
                n += 1
                print(f"line_rate {m}: -> {lr} (linescan kit)")

        elif m == "MV-CI010-GS-NN":
            # SWIR/IR area or special; no published fps found — leave with note
            prev = r.get("remark") or ""
            if "fps_unverified" not in prev:
                r["remark"] = (
                    f"{prev} | fps_unverified: CI010-GS-NN no public full-frame fps "
                    "found; not filled"
                ).strip(" |")
                print(f"skip {m}: no public fps")

    AREA.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(AREA, rows)
    print(f"[area] updated n={n} -> {AREA}")

    # clear v2 garbled stubs
    if V2.exists():
        old_v2 = json.loads(V2.read_text(encoding="utf-8"))
        # decode proof for log
        for r in old_v2:
            m = r.get("model") or ""
            try:
                decoded = m.encode("gbk").decode("utf-8")
            except Exception:
                decoded = m
            print(f"remove v2 stub: {decoded!r}")
        V2.write_text("[]\n", encoding="utf-8")
        # also clear companion csv if any
        csv_path = V2.with_suffix(".csv")
        if csv_path.exists():
            csv_path.write_text("", encoding="utf-8")
        print(f"[v2] cleared {len(old_v2)} mojibake category stubs from {V2.name}")


if __name__ == "__main__":
    main()
