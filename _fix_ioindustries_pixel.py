"""Fill IO Industries pixel_um (+ sensor where user/official mapping is clear)."""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean" / "ioindustries_cameras.json"

# Standard pixel sizes (µm) for known sensors
SENSOR_PX: dict[str, float] = {
    "IMX174": 5.86,
    "IMX183": 2.4,
    "IMX249": 5.86,
    "IMX250": 3.45,
    "IMX252": 3.45,
    "IMX253": 3.45,
    "IMX255": 3.45,
    "IMX264": 3.45,
    "IMX265": 3.45,
    "IMX273": 3.45,
    "IMX287": 6.9,
    "IMX304": 3.45,
    "IMX305": 3.45,
    "IMX387": 3.45,
    "IMX420": 4.5,
    "IMX425": 4.5,
    "IMX530": 2.74,
    "IMX536": 2.74,
    "IMX540": 2.74,
    "IMX541": 2.74,
    "IMX542": 2.74,
    "GMAX3265": 3.2,
    "GMAX0505": 2.5,
    "GMAX0505RF": 2.5,
    "GMAX2509": 2.5,
    "XGS45000": 3.2,
    "GSPRINT4521": 4.5,
    "GSPRINT4510": 4.5,
    "CMV2000": 5.5,
    "CMV4000": 5.5,
    "CMV12000": 5.5,
    "CMV50000": 4.6,
}

# Explicit model patches (user + resolution-consistent choices)
# Redwood 45MP @ 8192x5468 → XGS45000 class 3.2µm (not GMAX3265 65MP full array)
MODEL_FIX: dict[str, dict] = {
    # SDI
    "2KSDI-Mini": {
        "sensor": "IMX265",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO 2KSDI-Mini official IMX265 3.45um",
    },
    "2KSDI-Mini RS": {
        "sensor": "IMX183",
        "pixel_um": 2.4,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "shutter": "Rolling",
        "note": "IO 2KSDI-Mini RS official IMX183 2.4um rolling",
    },
    "4KSDI-Mini": {
        "sensor": "IMX305",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO 4KSDI-Mini official IMX305 3.45um",
    },
    "4KSDI-Mini RS": {
        "sensor": "IMX183",
        "pixel_um": 2.4,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "shutter": "Rolling",
        "note": "IO 4KSDI-Mini RS official IMX183 2.4um rolling",
    },
    "8KSDI": {
        "sensor": "XGS45000",
        "pixel_um": 3.2,
        "sensor_manufacturer": "onsemi",
        "chip_vendor_guess": "onsemi",
        "sensor_type": "CMOS",
        "note": "IO 8KSDI official XGS45000 3.2um",
    },
    # Flare (user: Sony/Gpixel platform)
    "Flare 2MP CL": {
        "sensor": "IMX249",
        "pixel_um": 5.86,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Flare 2MP: IMX249 class 5.86um (user/Sony map)",
    },
    "Flare 4MP CL": {
        "sensor": "IMX265",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Flare 4MP: IMX264/265 class → IMX265 3.45um",
    },
    "Flare 12MP CL": {
        "sensor": "IMX304",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Flare 12MP: IMX304 3.45um",
    },
    "Flare 12MP CX": {
        "sensor": "IMX304",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Flare 12MP CX: IMX304 3.45um",
    },
    "Flare 48MP CX": {
        "sensor": "GMAX3265",
        "pixel_um": 3.2,
        "sensor_manufacturer": "Gpixel",
        "chip_vendor_guess": "Gpixel",
        "sensor_type": "CMOS",
        "note": "IO Flare 48MP: GMAX3265 3.2um",
    },
    # Redwood
    "Redwood 5MP CQ": {
        "sensor": "IMX264",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 5MP: IMX264/265 class 3.45um",
    },
    "Redwood 5MP CX": {
        "sensor": "IMX264",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 5MP: IMX264/265 class 3.45um",
    },
    "Redwood 10MP CQ": {
        "sensor": "IMX536",
        "pixel_um": 2.74,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 10MP: IMX536 Pregius S 2.74um",
    },
    "Redwood 10MP CX": {
        "sensor": "IMX536",
        "pixel_um": 2.74,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 10MP: IMX536 Pregius S 2.74um",
    },
    "Redwood 12MP CQ": {
        "sensor": "IMX304",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 12MP: IMX304 3.45um",
    },
    "Redwood 12MP CX": {
        "sensor": "IMX304",
        "pixel_um": 3.45,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 12MP: IMX304 3.45um",
    },
    "Redwood 21MP CQ": {
        "sensor": "IMX541",
        "pixel_um": 2.74,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 21MP: IMX541/542 class 2.74um",
    },
    "Redwood 21MP CX": {
        "sensor": "IMX541",
        "pixel_um": 2.74,
        "sensor_manufacturer": "Sony",
        "chip_vendor_guess": "Sony",
        "sensor_type": "CMOS",
        "note": "IO Redwood 21MP: IMX541/542 class 2.74um",
    },
    "Redwood 45MP CQ": {
        "sensor": "XGS45000",
        "pixel_um": 3.2,
        "sensor_manufacturer": "onsemi",
        "chip_vendor_guess": "onsemi",
        "sensor_type": "CMOS",
        "note": "IO Redwood 45MP official 8192x5468 3.2um (XGS45000 class)",
    },
    "Redwood 45MP CX": {
        "sensor": "XGS45000",
        "pixel_um": 3.2,
        "sensor_manufacturer": "onsemi",
        "chip_vendor_guess": "onsemi",
        "sensor_type": "CMOS",
        "note": "IO Redwood 45MP official 8192x5468 3.2um (XGS45000 class)",
    },
    "Redwood 65MP CQ": {
        "sensor": "GMAX3265",
        "pixel_um": 3.2,
        "sensor_manufacturer": "Gpixel",
        "chip_vendor_guess": "Gpixel",
        "sensor_type": "CMOS",
        "note": "IO Redwood 65MP: GMAX3265 3.2um",
    },
    "Redwood 65MP CX": {
        "sensor": "GMAX3265",
        "pixel_um": 3.2,
        "sensor_manufacturer": "Gpixel",
        "chip_vendor_guess": "Gpixel",
        "sensor_type": "CMOS",
        "note": "IO Redwood 65MP: GMAX3265 3.2um",
    },
    # Victorem explicit official
    "Victorem 262G41 CX": {
        "sensor": "GMAX0505RF",
        "pixel_um": 2.5,
        "sensor_manufacturer": "Gpixel",
        "chip_vendor_guess": "Gpixel",
        "sensor_type": "CMOS",
        "note": "IO Victorem 262G41 official GMAX0505RF 2.5um 5120x5120",
    },
    "Volucam 262G41": {
        "sensor": "GMAX0505RF",
        "pixel_um": 2.5,
        "sensor_manufacturer": "Gpixel",
        "chip_vendor_guess": "Gpixel",
        "sensor_type": "CMOS",
        "note": "IO Volucam 262G41: GMAX0505RF 2.5um (shared platform)",
    },
}


def _px_from_sensor(sensor: str | None) -> float | None:
    if not sensor:
        return None
    s = str(sensor).strip().upper().replace(" ", "")
    for key, px in SENSOR_PX.items():
        if key.upper().replace(" ", "") in s:
            return px
    return None


def main() -> None:
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        old_px = r.get("pixel_um")
        old_s = r.get("sensor")
        patch = copy.deepcopy(MODEL_FIX.get(m) or {})
        note = patch.pop("note", None)

        if patch:
            for k, v in patch.items():
                r[k] = v
        else:
            # Victorem/Volucam etc.: keep resolution-matched catalog sensor, fill pixel only
            px = _px_from_sensor(r.get("sensor"))
            if px is not None and (old_px is None or float(old_px or 0) <= 0):
                r["pixel_um"] = px
                note = f"pixel from sensor {r.get('sensor')} standard {px}um"
                # manufacturer guess
                s = str(r.get("sensor") or "").upper()
                if s.startswith("IMX"):
                    r["sensor_manufacturer"] = r.get("sensor_manufacturer") or "Sony"
                    r["chip_vendor_guess"] = "Sony"
                elif "GMAX" in s or "GSPRINT" in s:
                    r["sensor_manufacturer"] = r.get("sensor_manufacturer") or "Gpixel"
                    r["chip_vendor_guess"] = "Gpixel"

        if r.get("pixel_um") in (None, "", 0) or (
            isinstance(r.get("pixel_um"), (int, float)) and float(r["pixel_um"]) <= 0
        ):
            px = _px_from_sensor(r.get("sensor"))
            if px is not None:
                r["pixel_um"] = px

        if note and (old_px != r.get("pixel_um") or old_s != r.get("sensor")):
            prev = r.get("remark") or ""
            if "pixel_fill" not in prev:
                r["remark"] = (
                    f"{prev} | pixel_fill: {old_px}->{r.get('pixel_um')} "
                    f"sensor {old_s}->{r.get('sensor')}; {note}"
                ).strip(" |")
            n += 1
            print(f"  {m}: px {old_px}->{r.get('pixel_um')}  sensor {old_s}->{r.get('sensor')}")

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

    missing = [
        r.get("model")
        for r in rows
        if r.get("pixel_um") in (None, "")
        or (isinstance(r.get("pixel_um"), (int, float)) and float(r["pixel_um"]) <= 0)
    ]
    print(f"[done] updated={n} still_missing_px={missing}")


if __name__ == "__main__":
    main()
