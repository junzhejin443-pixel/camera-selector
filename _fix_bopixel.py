"""Fix BOPIXEL (博视像元) missing pixel / fps from official + sensor datasheets."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from scrapers.lib.sensor_vendor import guess_sensor_vendor

PATH = Path(__file__).resolve().parent / "scrapers/storage/clean/bopixel_cameras.json"


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        sens = (r.get("sensor") or "").upper()

        # IMX927 105MP: 2.74 um (Sony / AVT HR peers); diagonal 39.7 mm matches
        if "IMX927" in sens or "105M100" in m:
            old = r.get("pixel_um")
            r["pixel_um"] = 2.74
            if not r.get("optical_format"):
                r["optical_format"] = '2.5"'
            r["mp"] = r.get("mp") or 105.0
            r["res_w"] = r.get("res_w") or 10248
            r["res_h"] = r.get("res_h") or 10248
            r["res_text"] = r.get("res_text") or "10248x10248"
            r["chip_vendor_guess"] = guess_sensor_vendor("IMX927")
            prev = r.get("remark") or ""
            if "pixel_imx927" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_imx927: {old}->2.74 Sony/AVT peer"
                ).strip(" |")
            n += 1
            print(f"pixel {m}: {old} -> 2.74")

        # BH-02M03K ultra-high: official product page 3300 fps, 4.5 um, GSPRINT4502
        # https://bopixel.com/product-pub-model/723.html  扫描帧率 3300fps
        # news: 2048x1216@3462 fps sensor max
        if m.startswith("BH-02M03K"):
            oldf = r.get("fps")
            r["fps"] = 3300.0
            r["fps_text"] = (
                "3300 fps full (bopixel product page); sensor max ~3462 fps 8bit"
            )
            r["data_source_fps"] = "official_bopixel_product_page"
            r["pixel_um"] = r.get("pixel_um") or 4.5
            r["shutter"] = r.get("shutter") or "Global"
            r["optical_format"] = r.get("optical_format") or '2/3"'
            r["sensor"] = r.get("sensor") or "GSPRINT4502"
            r["chip_vendor_guess"] = guess_sensor_vendor(r["sensor"])
            r["res_w"] = r.get("res_w") or 2048
            r["res_h"] = r.get("res_h") or 1216
            r["res_text"] = r.get("res_text") or "2048x1216"
            r["mp"] = r.get("mp") or 2.5
            r.pop("fps_est", None)
            r.pop("data_flag_fps", None)
            prev = r.get("remark") or ""
            if "fps_bh02" not in prev:
                r["remark"] = (
                    f"{prev} | fps_bh02: {oldf}->3300 official bopixel product page"
                ).strip(" |")
            n += 1
            print(f"fps {m}: {oldf} -> 3300")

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

    px_miss = sum(
        1
        for r in rows
        if r.get("pixel_um") is None or r.get("pixel_um") == ""
    )
    fps_miss = sum(
        1 for r in rows if r.get("fps") is None or r.get("fps") == ""
    )
    print(f"[done] touched={n} pixel_empty={px_miss} fps_empty={fps_miss}")


if __name__ == "__main__":
    main()
