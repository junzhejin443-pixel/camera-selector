"""Fill 凌云光 Luster ST3000 smart camera missing fps from official product pages."""
from __future__ import annotations

import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "luster_cameras.json"

FIXES: dict[str, dict] = {
    "ST3000-GE13-60M-08/12/16": {
        "fps": 60.0,
        "fps_text": "60 fps (official product page)",
        "data_source_fps": "official_luster_st3000_ge13_page",
        "res_w": 1216,
        "res_h": 1024,
        "res_text": "1216x1024",
        "mp": 1.25,
        "shutter": "Global",
        "color": "Mono",
        "color_zh": "黑白",
        "interface": "GigE Vision",
        "note": "https://www.lusterinc.com/smart-camera/st3000-ge13-60m-08-12-16/ 帧率 60fps 分辨率 1216×1024",
    },
    "ST3000-GE30-40M-08/12/16": {
        "fps": 40.0,
        "fps_text": "40 fps (official product page)",
        "data_source_fps": "official_luster_st3000_ge30_page",
        "res_w": 2048,
        "res_h": 1536,
        "res_text": "2048x1536",
        "pixel_um": 3.45,
        "mp": 3.15,
        "shutter": "Global",
        "color": "Mono",
        "color_zh": "黑白",
        "interface": "GigE Vision",
        "sensor": "IMX265",
        "note": "https://www.lusterinc.com/smart-camera/st3000-ge30-40m-08-12-16/ 帧率 40fps 2048×1536",
    },
    "ST3000-GE50-40M-08/12/16": {
        "fps": 40.0,
        "fps_text": "40 fps (official product page)",
        "data_source_fps": "official_luster_st3000_ge50_page",
        "res_w": 2432,
        "res_h": 2048,
        "res_text": "2432x2048",
        "pixel_um": 3.45,
        "mp": 4.98,
        "shutter": "Global",
        "color": "Mono",
        "color_zh": "黑白",
        "interface": "GigE Vision",
        "sensor": "IMX264",
        "note": "https://www.lusterinc.com/smart-camera/st3000-ge50-40m-08-12-16/ 帧率 40fps 2432×2048",
    },
}


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = FIXES.get(m)
        if not patch:
            continue
        old = r.get("fps")
        for k, v in patch.items():
            if k == "note":
                continue
            r[k] = v
        prev = r.get("remark") or ""
        note = patch["note"]
        if "fps_fill" not in prev:
            r["remark"] = f"{prev} | fps_fill: {old} -> {r['fps']}; {note}".strip(" |")
        n += 1
        print(f"{m}: {old} -> {r['fps']} res={r['res_w']}x{r['res_h']}")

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
