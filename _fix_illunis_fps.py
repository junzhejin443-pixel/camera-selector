"""Fill illunis EMC missing fps from official sell sheets / product pages / CL siblings.

Policy:
  - fps = official Camera Link Full max (8-bit) when published
  - EMB (Embedded) uses same full-res max as CL Full sibling/sheet when no separate EMB table
  - record source in data_source_fps / fps_text
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "illunis_cameras.json"

# Exact model -> patch
UPDATES: dict[str, dict] = {
    # ---- EMC-65 GMAX3265: sell sheet CL Full 9.4 fps ----
    "EMC-65-C-CL": {
        "fps": 9.4,
        "fps_text": "9.4 fps Full CL 8-bit; 4.9 Medium; 2.4 Base",
        "data_source_fps": "official_emc65_cl_sell_sheet",
        "note": "illunis EMC-65-CL sell sheet: 9.4 fps Full 8/8bit DECA",
    },
    "EMC-65-M-CL": {
        "fps": 9.4,
        "fps_text": "9.4 fps Full CL 8-bit; 4.9 Medium; 2.4 Base",
        "data_source_fps": "official_emc65_cl_sell_sheet",
        "note": "same EMC-65-CL sell sheet mono",
    },
    "EMC-65-C-EMB": {
        "fps": 9.4,
        "fps_text": "9.4 fps full-res class (EMB; same as CL Full sheet max)",
        "data_source_fps": "official_emc65_cl_sell_sheet_emb_same_sensor",
        "note": "EMB no separate fps table; use CL Full max 9.4 from sell sheet",
    },
    "EMC-65-M-EMB": {
        "fps": 9.4,
        "fps_text": "9.4 fps full-res class (EMB; same as CL Full sheet max)",
        "data_source_fps": "official_emc65_cl_sell_sheet_emb_same_sensor",
        "note": "EMB no separate fps table; use CL Full max 9.4 from sell sheet",
    },
    # ---- EMC-51 GMAX4651: manual max Full 10.1 fps ----
    "EMC-51-C-CL": {
        "fps": 10.1,
        "fps_text": "10.1 fps Full CL 8-bit / DECA; 5.0 Medium",
        "data_source_fps": "official_emc_manual_emc51",
        "note": "EMC Manual Rev A: EMC 51 Max Frame Rate Full Res 8-bit 10.1 fps",
    },
    "EMC-51-M-CL": {
        "fps": 10.1,
        "fps_text": "10.1 fps Full CL 8-bit / DECA; 5.0 Medium",
        "data_source_fps": "official_emc_manual_emc51",
        "note": "EMC Manual Rev A: EMC 51 mono",
    },
    "EMC-51-C-EMB": {
        "fps": 10.1,
        "fps_text": "10.1 fps full-res class (EMB; same as CL Full manual max)",
        "data_source_fps": "official_emc_manual_emc51_emb_same_sensor",
        "note": "EMB uses CL Full max 10.1 from EMC manual",
    },
    "EMC-51-M-EMB": {
        "fps": 10.1,
        "fps_text": "10.1 fps full-res class (EMB; same as CL Full manual max)",
        "data_source_fps": "official_emc_manual_emc51_emb_same_sensor",
        "note": "EMB uses CL Full max 10.1 from EMC manual",
    },
    # ---- EMC-103 EMB: product page / sell sheet ~6–6.5; CL sibling already 6.0 ----
    "EMC-103-C-EMB": {
        "fps": 6.5,
        "fps_text": "6.5 fps Full CL class (sell sheet); EMB same sensor max class",
        "data_source_fps": "official_emc103_cl_sell_sheet_emb",
        "note": "EMC-103-CL sell sheet 6.5 fps Full; product page also ~6 fps; EMB no separate table",
    },
    "EMC-103-M-EMB": {
        "fps": 6.5,
        "fps_text": "6.5 fps Full CL class (sell sheet); EMB same sensor max class",
        "data_source_fps": "official_emc103_cl_sell_sheet_emb",
        "note": "EMC-103-CL sell sheet 6.5 fps Full mono EMB",
    },
    # Align CL siblings to sell-sheet 6.5 if currently 6.0
    "EMC-103-C-CL": {
        "fps": 6.5,
        "fps_text": "6.5 fps Full CL 8-bit / DECA; 3.0 Medium; 1.5 Base",
        "data_source_fps": "official_emc103_cl_sell_sheet",
        "note": "EMC-103-CL sell sheet: 6.5 fps Full (was 6.0 product-page round)",
        "only_if_empty_or_update": True,
    },
    "EMC-103-M-CL": {
        "fps": 6.5,
        "fps_text": "6.5 fps Full CL 8-bit / DECA; 3.0 Medium; 1.5 Base",
        "data_source_fps": "official_emc103_cl_sell_sheet",
        "note": "EMC-103-CL sell sheet: 6.5 fps Full mono",
        "only_if_empty_or_update": True,
    },
    # ---- EMC-250 EMB: sibling CL 2.4 fps ----
    "EMC-250-C-EMB": {
        "fps": 2.4,
        "fps_text": "2.4 fps full-res (same as CL Full / LI8020 family)",
        "data_source_fps": "sibling_emc250_cl_and_manual",
        "note": "EMC-250-*-CL already 2.4; manual/expo notes 2.4 full res; EMB same sensor",
    },
    "EMC-250-M-EMB": {
        "fps": 2.4,
        "fps_text": "2.4 fps full-res (same as CL Full / LI8020 family)",
        "data_source_fps": "sibling_emc250_cl_and_manual",
        "note": "EMC-250-*-CL already 2.4 mono EMB",
    },
}


def empty(v) -> bool:
    if v is None or v == "":
        return True
    try:
        return float(v) <= 0
    except Exception:
        return True


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = UPDATES.get(m)
        if not patch:
            continue
        only_update = patch.get("only_if_empty_or_update")
        if only_update and not empty(r.get("fps")) and abs(float(r["fps"]) - float(patch["fps"])) < 0.01:
            # already exact
            continue
        old = r.get("fps")
        r["fps"] = patch["fps"]
        r["fps_text"] = patch.get("fps_text")
        r["data_source_fps"] = patch.get("data_source_fps")
        r.pop("fps_est", None)
        prev = r.get("remark") or ""
        note = patch.get("note", "")
        tag = f"fps_fill: {old} -> {patch['fps']}; {note}"
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | {tag}".strip(" |")
        n += 1
        print(f"{m}: {old} -> {patch['fps']}")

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
    print(f"[done] filled={n} wrote {PATH}")


if __name__ == "__main__":
    main()
