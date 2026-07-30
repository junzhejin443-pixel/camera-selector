"""1) Hikrobot linescan: Teledyne DALSA placeholder → Gpixel GL default.
2) Ingest 南北微 RGBIC + SmartSens LA linescan sensors into clean + sensor_library.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"
CURATED = Path(__file__).resolve().parent / "scrapers" / "storage" / "curated_sensors.json"
HIK_LS = CLEAN / "hikrobot_linescan_cameras.json"
SENSOR_LIB = CLEAN / "sensor_library.json"
TODAY = date.today().isoformat()


def fnum(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        m = re.search(r"[\d.]+", str(v))
        return float(m.group(0)) if m else None


def gpixel_for_cam(r: dict) -> tuple[str, str, str]:
    """Default 辰芯 mapping by res/pixel (Hikrobot 40-camera pattern)."""
    w, h, px = fnum(r.get("res_w")), fnum(r.get("res_h") or 1), fnum(r.get("pixel_um"))
    note_base = (
        "默认长光辰芯；海外规格书仅写CMOS。"
        "同规格候选: SmartSens LA / 南北微部分型号，后期有信息再判。"
    )
    if w is None or px is None:
        return "GL7004", "Gpixel", note_base + " fallback GL7004"
    if abs(px - 3.5) < 0.3 and w and w >= 16000:
        return "GL3516", "Gpixel", note_base + " 16K@3.5→GL3516"
    if abs(px - 7.0) < 0.3:
        if w and w >= 8000:
            return "GL7008", "Gpixel", note_base + " 8K@7→GL7008"
        if w and w >= 4000:
            return "GL7004", "Gpixel", note_base + " 4K@7→GL7004"
        return "GL3504", "Gpixel", note_base + " 2K@7→GL3504"
    if abs(px - 5.0) < 0.3 and h and h >= 64:
        if w and w >= 16000:
            return "GLT5016", "Gpixel", note_base + " TDI16K@5"
        if w and w >= 8000:
            return "GLT5009", "Gpixel", note_base + " TDI8K@5"
    if w and w >= 16000:
        return "GL3516", "Gpixel", note_base + " res-fallback 16K"
    if w and w >= 8000:
        return "GL7008", "Gpixel", note_base + " res-fallback 8K"
    return "GL7004", "Gpixel", note_base + " res-fallback 4K"


def sensor_row(
    model: str,
    brand: str,
    brand_en: str,
    res_w,
    res_h,
    pixel_um,
    *,
    series: str = "",
    category: str = "",
    line_rate_khz=None,
    line_rate_text: str | None = None,
    color: str = "Mono/Color",
    color_zh: str = "黑白/彩色",
    shutter: str = "Global Shutter",
    interface: str = "LVDS",
    url: str | None = None,
    remark: str | None = None,
    family: str | None = None,
) -> dict:
    return {
        "model": model,
        "brand": brand,
        "brand_en": brand_en,
        "series": series or brand_en,
        "category": category or f"线阵传感器",
        "scan_type": "line-scan",
        "product_kind": "sensor",
        "product_name": f"{brand_en} {model}",
        "family": family or series or brand_en,
        "sensor": model,
        "sensor_raw": model,
        "chip_vendor_guess": brand_en,
        "res_w": res_w,
        "res_h": res_h,
        "res_text": f"{res_w}x{res_h}" if res_h else str(res_w),
        "pixel_um": pixel_um,
        "optical_format": None,
        "shutter": shutter,
        "color": color,
        "color_zh": color_zh,
        "mp": None,
        "fps": None,
        "line_rate_khz": line_rate_khz,
        "line_rate_text": line_rate_text,
        "interface": interface,
        "lens_mount": None,
        "tdi_stages": None,
        "url": url,
        "docs_url": None,
        "source": url or "public_web_2026",
        "status": "curated",
        "scraped_at": TODAY,
        "remark": remark,
    }


# ---- SmartSens LA (公开新闻/选型页) ----
SMARTSENS_LA = [
    sensor_row(
        "SC430LA",
        "思特威",
        "SmartSens",
        4096,
        3,
        7.0,
        series="LA",
        category="线阵传感器-4K",
        line_rate_khz=200.0,
        line_rate_text="~200kHz@1-line; ~100kHz@3-line",
        remark="LA首颗4K线阵; 7.0um; 真彩三线; 公开稿",
        url="https://www.smartsenstech.com/mpage?id=199",
    ),
    sensor_row(
        "SC830LA",
        "思特威",
        "SmartSens",
        8192,
        4,
        None,  # 公开稿未稳定给出7um，留空避免误匹配
        series="LA",
        category="线阵传感器-8K",
        line_rate_khz=200.0,
        line_rate_text="~200kHz",
        remark="8K LA; mono 1-4线 / color RGBW; 像元尺寸公开稿未统一，待补",
        url="https://www.smartsenstech.com/en/mpage?id=225",
    ),
    sensor_row(
        "SC1630LA",
        "思特威",
        "SmartSens",
        16384,
        4,
        None,
        series="LA",
        category="线阵传感器-16K",
        line_rate_khz=None,
        remark="16K LA; 像元尺寸待官方datasheet补全",
        url="https://www.smartsenstech.com/en/mpage?id=225",
    ),
    sensor_row(
        "SC835LA",
        "思特威",
        "SmartSens",
        8192,
        4,
        None,
        series="LA",
        category="线阵传感器-8K",
        remark="2026升级版8K线阵(公开新闻); 参数待datasheet",
        url="https://www.smartsenstech.com/mpage?id=353",
    ),
    sensor_row(
        "SC1635LA",
        "思特威",
        "SmartSens",
        16384,
        4,
        None,
        series="LA",
        category="线阵传感器-16K",
        remark="2026升级版16K线阵(公开新闻); 参数待datasheet",
        url="https://www.smartsenstech.com/mpage?id=353",
    ),
]


# ---- 南北微 RGBIC ----
RGBIC = [
    sensor_row(
        "P7044SL",
        "南北微",
        "RGBIC",
        4096,
        1,
        7.0,
        series="P70",
        category="线阵传感器-4K",
        line_rate_khz=200.0,
        line_rate_text="~200kHz single line",
        color="Mono",
        color_zh="黑白",
        remark="4K单线 7.0um; VisionChina/展会公开",
        url="https://www.visionchinashow.net/txw_sz/exhibit/detail.html?id=1602&infoid=5839",
    ),
    sensor_row(
        "P7044ML",
        "南北微",
        "RGBIC",
        4096,
        4,
        7.0,
        series="P70",
        category="线阵传感器-4K",
        line_rate_khz=None,
        remark="4K多线 7.0um; 与P7044同系列",
        url="https://www.rgbic.com/cn/",
    ),
    sensor_row(
        "P5088SL",
        "南北微",
        "RGBIC",
        8192,
        1,
        5.0,
        series="P50",
        category="线阵传感器-8K",
        color="Mono",
        color_zh="黑白",
        remark="8K单线 5.0um; 可4K@10um模式",
        url="https://www.rgbic.com/cn/news/P5088.html",
    ),
    sensor_row(
        "P5088ML",
        "南北微",
        "RGBIC",
        8192,
        16,
        5.0,
        series="P50",
        category="线阵传感器-8K",
        remark="8K多线(最多16行) 5.0um; 兼容4K@10um",
        url="https://www.rgbic.com/cn/news/P5088.html",
    ),
    sensor_row(
        "P508812",
        "南北微",
        "RGBIC",
        8192,
        12,
        5.0,
        series="P50",
        category="线阵传感器-8K",
        color="Color",
        color_zh="彩色",
        remark="8K 12线彩色 5.0um GS+CDS",
        url="https://m.rgbic.com/cn/news/P508812.html",
    ),
    sensor_row(
        "P501612",
        "南北微",
        "RGBIC",
        16384,
        12,
        5.0,
        series="P50",
        category="线阵传感器-16K",
        color="Color",
        color_zh="彩色",
        remark="16K 12线彩色 5.0um; TDI相关",
        url="https://m.rgbic.com/cn/news/P501612.html",
    ),
    sensor_row(
        "P5012ML",
        "南北微",
        "RGBIC",
        12288,
        4,
        5.0,
        series="P50",
        category="线阵传感器-12K",
        remark="12K多线 5.0um; 展会公开",
        url="https://visionchinashow.net/txw_sh/news/detail.html?id=5430",
    ),
]


def to_library_entry(row: dict) -> dict:
    return {
        "sensor": row["sensor"],
        "sensor_key": row["sensor"].upper().replace(" ", ""),
        "chip_vendor": row["brand_en"],
        "chip_vendor_guess": row["brand_en"],
        "res_w": row.get("res_w"),
        "res_h": row.get("res_h"),
        "res_text": row.get("res_text"),
        "pixel_um": row.get("pixel_um"),
        "optical_format": row.get("optical_format"),
        "shutter": row.get("shutter") or "Global",
        "color": row.get("color"),
        "technology": "CMOS line-scan",
        "mp": None,
        "sheet": row.get("brand_en"),
        "source": row.get("source") or row.get("url"),
        "status": "curated_linescan",
        "scraped_at": TODAY,
        "remark": row.get("remark"),
        "camera_count": 0,
        "camera_brands": "",
        "camera_models": "",
        "cameras": [],
    }


def merge_sensor_library(extra: list[dict]) -> int:
    lib = json.loads(SENSOR_LIB.read_text(encoding="utf-8"))
    by_key = {
        (s.get("sensor_key") or s.get("sensor") or "").upper().replace(" ", ""): s
        for s in lib
    }
    added = 0
    for row in extra:
        e = to_library_entry(row)
        k = e["sensor_key"]
        if k in by_key:
            # update missing fields only
            prev = by_key[k]
            for fld in ("res_w", "res_h", "pixel_um", "remark", "source", "chip_vendor"):
                if prev.get(fld) in (None, "") and e.get(fld) not in (None, ""):
                    prev[fld] = e[fld]
            prev["status"] = prev.get("status") or "curated_linescan"
            continue
        lib.append(e)
        by_key[k] = e
        added += 1
    SENSOR_LIB.write_text(json.dumps(lib, ensure_ascii=False, indent=2), encoding="utf-8")
    return added


def fix_hikrobot() -> list[dict]:
    rows = json.loads(HIK_LS.read_text(encoding="utf-8"))
    curated = json.loads(CURATED.read_text(encoding="utf-8")) if CURATED.exists() else {}
    hk = curated.setdefault("hikrobot", {})
    log = []
    n = 0
    for r in rows:
        old = (r.get("sensor") or "").strip()
        if "DALSA" not in old.upper():
            continue
        sens, vend, note = gpixel_for_cam(r)
        r["sensor"] = sens
        r["chip_vendor_guess"] = vend
        r["sensor_manufacturer"] = vend
        r["sensor_confidence"] = "medium"
        r["sensor_source"] = note
        r["_sensor_source"] = "gpixel_default_hik_linescan"
        r["remark"] = (
            f"原 Teledyne DALSA 占位 → {sens}（辰芯默认）; {note}"
        )
        model = r.get("model") or ""
        hk[model] = {
            "sensor": sens,
            "chip_vendor": vend,
            "source": note,
            "confidence": "medium",
            "alternatives": "SmartSens LA / RGBIC(南北微) possible; re-judge later",
        }
        log.append(
            {
                "model": model,
                "old": old,
                "new": sens,
                "res": f"{r.get('res_w')}x{r.get('res_h')}",
                "pixel_um": r.get("pixel_um"),
                "note": note,
            }
        )
        n += 1
    HIK_LS.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    curated["hikrobot"] = hk
    CURATED.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")
    if log:
        with (CLEAN / "hikrobot_dalsa_to_gpixel_log.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            w = csv.DictWriter(f, fieldnames=list(log[0].keys()))
            w.writeheader()
            w.writerows(log)
    print(f"[hik] fixed DALSA→Gpixel: {n}")
    for row in log:
        print(f"  {row['model']}: {row['old']} -> {row['new']}  ({row['res']}@{row['pixel_um']})")
    return log


def main() -> None:
    # write brand sensor files
    ss_path = CLEAN / "smartsens_linescan_sensors.json"
    rgbic_path = CLEAN / "rgbic_linescan_sensors.json"
    ss_path.write_text(json.dumps(SMARTSENS_LA, ensure_ascii=False, indent=2), encoding="utf-8")
    rgbic_path.write_text(json.dumps(RGBIC, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[ss] wrote {len(SMARTSENS_LA)} -> {ss_path.name}")
    print(f"[rgbic] wrote {len(RGBIC)} -> {rgbic_path.name}")

    # also CSV for convenience
    for path, rows in [(ss_path, SMARTSENS_LA), (rgbic_path, RGBIC)]:
        csv_path = path.with_suffix(".csv")
        keys = list(rows[0].keys())
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    added = merge_sensor_library(SMARTSENS_LA + RGBIC)
    print(f"[sensor_library] added {added} new PNs")

    fix_hikrobot()
    print("done")


if __name__ == "__main__":
    main()
