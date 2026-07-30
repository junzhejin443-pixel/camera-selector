"""Verify MV-SUA135 vs official site; set sensor to ams Mira130."""
from __future__ import annotations

import json
from pathlib import Path

AREA = Path("scrapers/storage/clean/mindvision_cameras.json")
CUR = Path("scrapers/storage/curated_sensors.json")

note = (
    "官网 mindvision.com.cn/archives/11632: 1/4in CMOS, 1280x1080, 2.7um, USB3, 无写PN。"
    "AR0135公开规格为1/3in 1280x960@3.75um，不匹配官网。"
    "规格吻合 ams Mira130: 1280x1080 / 1.3MP / 1/4in / 2.7um / Global Shutter。"
    "备选 SmartSens SC132 类(亦有1280x1080@2.7 GS)。优先 Mira130。"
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
    r["pixel_um"] = 2.7
    r["optical_format"] = '1/4"'
    r["sensor_confidence"] = "medium_high"
    r["sensor_source"] = note
    r["_sensor_source"] = "official_site_spec_match"
    r["remark"] = note
    r["url"] = "https://www.mindvision.com.cn/archives/11632"
    mv[m] = {
        "sensor": "Mira130",
        "chip_vendor": "ams",
        "source": note,
        "confidence": "medium_high",
    }
    print(m, "-> Mira130 / ams")

AREA.write_text(json.dumps(area, ensure_ascii=False, indent=2), encoding="utf-8")
CUR.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
print("done")
