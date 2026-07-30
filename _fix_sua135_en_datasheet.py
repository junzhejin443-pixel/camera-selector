"""Align MV-SUA135GM to MindVision English datasheet MV-QR-CP-19-0308 EN (A1)."""
from __future__ import annotations

import json
from pathlib import Path

AREA = Path("scrapers/storage/clean/mindvision_cameras.json")
CUR = Path("scrapers/storage/curated_sensors.json")

note = (
    "英文站 mindvision.ltd + EN datasheet MV-QR-CP-19-0308 A1: "
    "Sensor=1/4in CMOS (无PN), Pixel=2.7um, 1.3MP, Resolution=1280x1080@120.5FPS, Global, Mono, USB3. "
    "不写 AR0135。onsemi AR0135 为 1/3in 1280x960@3.75um，与 EN 规格书不符。"
    "规格更接近 ams Mira130 (1280x1080 / 2.7um / 1/4in / GS)。"
)

area = json.loads(AREA.read_text(encoding="utf-8"))
cur = json.loads(CUR.read_text(encoding="utf-8"))
mv = cur.setdefault("mindvision", {})

for r in area:
    m = r.get("model") or ""
    if not m.startswith("MV-SUA135"):
        continue
    r["sensor"] = "Mira130"
    r["chip_vendor_guess"] = "ams"
    r["sensor_manufacturer"] = "ams"
    r["res_w"] = 1280
    r["res_h"] = 1080
    r["res_text"] = "1280x1080"
    r["pixel_um"] = 2.7
    r["mp"] = 1.38
    r["fps"] = 120.5
    r["optical_format"] = '1/4"'
    r["shutter"] = "Global"
    r["color"] = "Mono"
    r["interface"] = "USB3 Vision"
    r["sensor_confidence"] = "medium_high"
    r["sensor_source"] = note
    r["_sensor_source"] = "mindvision_en_datasheet_QR_CP_19_0308"
    r["remark"] = note
    r["docs_url"] = "https://www.mindvision.ltd/sys-pd/267.html"
    r["url"] = "https://www.mindvision.ltd/sys-pd/267.html"
    mv[m] = {
        "sensor": "Mira130",
        "chip_vendor": "ams",
        "source": note,
        "confidence": "medium_high",
    }
    print(m, "-> Mira130 | 1280x1080@2.7 1/4 GS 120.5fps")

AREA.write_text(json.dumps(area, ensure_ascii=False, indent=2), encoding="utf-8")
CUR.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
print("done")
