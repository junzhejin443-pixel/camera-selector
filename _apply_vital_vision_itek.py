"""Align itek_cameras.json sensors to Vital Vision (SG distributor) public table.

Source: https://vitalvisiontechnology.com/i-tek-cameras/
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scrapers.lib.sensor_vendor import guess_sensor_vendor  # noqa: E402

CLEAN = _ROOT / "scrapers" / "storage" / "clean"
ITEK = CLEAN / "itek_cameras.json"
CURATED = _ROOT / "scrapers" / "storage" / "curated_sensors.json"
HTML = _ROOT / "scrapers" / "storage" / "raw" / "itek" / "_vital_vision_itek.html"
SRC = "Vital Vision SG https://vitalvisiontechnology.com/i-tek-cameras/"

# 严格按代理：表为「-」时一律不保留推断 PN
KEEP_WHEN_BLANK: dict[str, tuple[str, str, str]] = {}


def clean_sensor(sens: str) -> str:
    s = sens.strip()
    s = re.sub(r"^(Pregius|Sony|Gpixel|Canon|ON\s*Semiconductor)\s+", "", s, flags=re.I)
    s = s.replace("GmaX", "GMAX").replace("Gmax", "GMAX")
    s = s.strip()
    m = re.match(r"(IMX\d+)", s, re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"(GMAX\d+)", s, re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"(GSPRINT\d+\w*)", s, re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"(CMV\d+)", s, re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"(PYTHON\s*\d+)", s, re.I)
    if m:
        return m.group(1).replace(" ", "").upper()
    m = re.match(r"(LI\d+\w*)", s, re.I)
    if m:
        return m.group(1).upper()
    # Canon 120MXSM / 120MXSC
    m = re.match(r"(120MXS[MC]?)", s, re.I)
    if m:
        return m.group(1).upper()
    return s


def parse_vital(html: str) -> dict[str, str | None]:
    """model on vital page -> sensor or None if '-'."""
    out: dict[str, str | None] = {}
    # >UA6M3ARGV-29M</a></td><td class="column-3">GigE</td><td class="column-4">IMX178</td>
    pat = re.compile(
        r">([A-Z]{2}[A-Z0-9][A-Z0-9\-/]*)\s*</a>\s*</td>\s*"
        r'<td class="column-3">[^<]*</td>\s*'
        r'<td class="column-4">([^<]*)</td>',
        re.I,
    )
    for m in pat.finditer(html):
        model = m.group(1).strip()
        sens = m.group(2).strip()
        if sens in {"-", "–", "—", "&nbsp;", ""}:
            out[model] = None
        else:
            out[model] = clean_sensor(sens)
    return out


def strip_color_suffix(model: str) -> str:
    """UA6M3ARGV-29M/C -> UA6M3ARGV-29 ; TTS246MNCXP10-5M/C -> TTS246MNCXP10-5"""
    m = model.strip()
    m = re.sub(r"/[MC]$", "", m, flags=re.I)
    # trailing M or C after digit (Vital style)
    m2 = re.sub(r"(?<=\d)[MC]$", "", m)
    return m2


def find_vital(model: str, vital: dict[str, str | None]) -> tuple[str, str | None] | None:
    cands = [
        model,
        re.sub(r"/[MC]$", "", model),
        re.sub(r"/[MC]$", "", model) + "M",
        re.sub(r"/[MC]$", "", model) + "C",
    ]
    base = re.sub(r"/[MC]$", "", model)
    # if ends with M/C
    if re.search(r"[MC]$", base):
        cands.append(base)
        cands.append(base[:-1] + "M")
        cands.append(base[:-1] + "C")
        cands.append(base[:-1])
    for c in cands:
        if c in vital:
            return c, vital[c]

    sb = strip_color_suffix(model)
    for vk, vs in vital.items():
        if strip_color_suffix(vk) == sb:
            return vk, vs
    return None


def keep_blank_rule(model: str) -> tuple[str, str, str] | None:
    for pref, val in KEEP_WHEN_BLANK.items():
        if model.upper().startswith(pref.upper()):
            return val
    return None


def main() -> None:
    html = HTML.read_text(encoding="utf-8", errors="replace")
    vital = parse_vital(html)
    print(f"vital models={len(vital)} with_pn={sum(1 for v in vital.values() if v)}")

    cams = json.loads(ITEK.read_text(encoding="utf-8"))
    curated = json.loads(CURATED.read_text(encoding="utf-8"))
    itek_c = curated.setdefault("itek", {})

    changed = []
    same = 0
    no_match = []
    blank_kept = []
    blank_cleared = []

    for cam in cams:
        model = cam.get("model") or ""
        hit = find_vital(model, vital)
        if not hit:
            no_match.append(model)
            continue
        vkey, sens = hit
        old = (cam.get("sensor") or "").strip() or None

        if sens is None:
            keep = keep_blank_rule(model)
            if keep:
                new_s, vendor, conf = keep
                cam["sensor"] = new_s
                cam["chip_vendor_guess"] = vendor
                cam["sensor_manufacturer"] = vendor
                cam["sensor_confidence"] = conf
                cam["sensor_source"] = f"代理表='-'，保留规格推断 {new_s}; {SRC}"
                cam["_sensor_source"] = "vital_blank_kept_research"
                cam["remark"] = cam["sensor_source"]
                itek_c[model] = {
                    "sensor": new_s,
                    "chip_vendor": vendor,
                    "source": cam["sensor_source"],
                    "confidence": conf,
                }
                blank_kept.append((model, new_s))
                if old != new_s:
                    changed.append(
                        {
                            "model": model,
                            "vital_key": vkey,
                            "old": old or "",
                            "new": new_s,
                            "action": "vital_blank_keep_research",
                        }
                    )
            else:
                if old:
                    cam["sensor"] = None
                    cam["chip_vendor_guess"] = None
                    cam["sensor_manufacturer"] = None
                    cam["sensor_confidence"] = "none"
                    cam["sensor_source"] = f"代理表 Sensor='-'; {SRC}"
                    cam["_sensor_source"] = "vital_vision_blank"
                    cam["remark"] = f"代理不公布 PN；{SRC}"
                    if model in itek_c:
                        # keep curated note
                        itek_c[model] = {
                            "sensor": None,
                            "chip_vendor": None,
                            "source": f"vital blank; {SRC}",
                            "confidence": "none",
                        }
                    blank_cleared.append((model, old))
                    changed.append(
                        {
                            "model": model,
                            "vital_key": vkey,
                            "old": old,
                            "new": "",
                            "action": "clear_vital_blank",
                        }
                    )
            continue

        new_s = sens
        vendor = guess_sensor_vendor(new_s) or "Unknown"
        if "120MX" in new_s.upper() or new_s.upper().startswith("LI"):
            vendor = "Canon"

        if old and old.upper().replace(" ", "") == new_s.upper().replace(" ", ""):
            same += 1
            cam["sensor"] = new_s
            cam["chip_vendor_guess"] = vendor
            cam["sensor_manufacturer"] = vendor
            cam["sensor_confidence"] = "high"
            cam["sensor_source"] = SRC
            cam["_sensor_source"] = "vital_vision"
            cam["remark"] = f"✅代理确认 {new_s}；{SRC}"
            itek_c[model] = {
                "sensor": new_s,
                "chip_vendor": vendor,
                "source": SRC,
                "confidence": "high",
            }
            continue

        cam["sensor"] = new_s
        cam["chip_vendor_guess"] = vendor
        cam["sensor_manufacturer"] = vendor
        cam["sensor_confidence"] = "high"
        cam["sensor_source"] = SRC
        cam["_sensor_source"] = "vital_vision"
        cam["remark"] = f"✅按代理 Vital Vision: {old or '空'} → {new_s}；{SRC}"
        itek_c[model] = {
            "sensor": new_s,
            "chip_vendor": vendor,
            "source": SRC,
            "confidence": "high",
        }
        changed.append(
            {
                "model": model,
                "vital_key": vkey,
                "old": old or "",
                "new": new_s,
                "action": "set_from_vital",
            }
        )

    ITEK.write_text(json.dumps(cams, ensure_ascii=False, indent=2), encoding="utf-8")
    curated["itek"] = itek_c
    CURATED.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")

    logp = CLEAN / "itek_vital_vision_apply_log.csv"
    rows = changed
    if rows:
        with logp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    print(
        f"changed={len(changed)} already_same={same} "
        f"blank_kept={len(blank_kept)} blank_cleared={len(blank_cleared)} "
        f"no_vital_match={len(no_match)}"
    )
    print("=== set_from_vital / changes ===")
    for c in changed:
        print(f"  {c['model']}: {c['old']} -> {c['new']} [{c['action']}]")
    if blank_kept:
        print("=== vital blank kept research ===")
        for m, s in blank_kept:
            print(f"  {m}: {s}")
    if blank_cleared:
        print("=== cleared (vital blank) ===")
        for m, o in blank_cleared:
            print(f"  {m}: cleared {o}")
    if no_match:
        print(f"=== no vital match ({len(no_match)}) ===")
        for m in no_match:
            print(f"  {m}")


if __name__ == "__main__":
    main()
