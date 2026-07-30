"""Fill missing line_rate_khz for residual linescan/TDI models.

Prefer official product pages; peer-family rates only with explicit note in remark.
Hamamatsu X-ray cameras publish m/min; convert via 0.4 mm element pitch → kHz.
"""
from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

CLEAN = Path(__file__).resolve().parent / "scrapers" / "storage" / "clean"

# file -> model -> patch
FIXES: dict[str, dict[str, dict]] = {
    "crevis_linescan_cameras.json": {
        # Crevis LV CL series (distributor catalogs / imagefocus / extechnology)
        "LV-M422C": {
            "line_rate_khz": 141.0,
            "line_rate_text": "141 kHz",
            "res_w": 2048,
            "res_h": 2,
            "res_text": "2048x2",
            "interface": "CL",
            "data_source_line_rate": "crevis_lv_catalog_distributors",
            "note": "Crevis LV-M422C max line rate 141 kHz (CL; peer tables also list ~144 kHz)",
        },
        "LV-M824C": {
            "line_rate_khz": 141.0,
            "line_rate_text": "141 kHz",
            "res_w": 4096,
            "res_h": 2,
            "res_text": "4096x2",
            "interface": "CL",
            "data_source_line_rate": "crevis_lv_catalog_distributors",
            "note": "Crevis LV-M824C max line rate 141 kHz (extechnology/imagefocus)",
        },
        "LV-M818C": {
            "line_rate_khz": 76.0,
            "line_rate_text": "76 kHz",
            "res_w": 8192,
            "res_h": 2,
            "res_text": "8192x2",
            "interface": "CL",
            "data_source_line_rate": "crevis_lv_catalog_distributors",
            "note": "Crevis LV-M818C max line rate 76 kHz (CL 8K dual-line)",
        },
        "LV-M8116C": {
            "line_rate_khz": 38.0,
            "line_rate_text": "38 kHz",
            "res_w": 16384,
            "res_h": 2,
            "res_text": "16384x2",
            "interface": "CL",
            "data_source_line_rate": "crevis_lv_catalog_distributors",
            "note": "Crevis LV-M8116C max line rate 38 kHz (CL 16K)",
        },
    },
    "ned_linescan_cameras.json": {
        "XCM2085DLCT3": {
            "line_rate_khz": 39.55,
            "line_rate_text": "39.55 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED XCM2085DLCT3 official: Line Rate 39.55 kHz",
        },
        "XCM4040DLMT4": {
            "line_rate_khz": 35.938,
            "line_rate_text": "35.938 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED XCM4040DLMT4 official: Line Rate 35.938 kHz",
        },
        "XCM4085TLCT6": {
            "line_rate_khz": 40.0,
            "line_rate_text": "40 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED XCM4085TLCT6 official: Line Rate 40 kHz trilinear",
        },
        "XCM8085DLMAT8": {
            "line_rate_khz": 77.55,
            "line_rate_text": "77.55 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED XCM8085DLMAT8 official: Line Rate 77.55 kHz dual-line",
        },
        "XCM8040SAT8": {
            "line_rate_khz": 33.58,
            "line_rate_text": "33.58 kHz",
            "data_source_line_rate": "official_ned_datasheet_distributor",
            "note": "NED XCM8040SAT8: Scan Rate 29.8 us / 33.58 kHz (CLISBee-S)",
        },
        "XCM16K80SAT8": {
            "line_rate_khz": 36.33,
            "line_rate_text": "36.33 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED XCM16K80SAT8 official: Line Rate 36.33 kHz @ 16384",
        },
        "NUCLi7370AT6": {
            "line_rate_khz": 17.5,
            "line_rate_text": "17.5 kHz (6-tap); 11.3 kHz (3-tap)",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED NUCLi7370AT6 official: 17.5 kHz 6-tap / 11.3 kHz 3-tap",
        },
        "SU2020": {
            "line_rate_khz": 9.1,
            "line_rate_text": "9.1 kHz",
            "data_source_line_rate": "official_ned_product_page",
            "note": "NED SU2020 official: Line Rate 9.1 kHz",
        },
        "SU2025GIG": {
            "line_rate_khz": 11.4,
            "line_rate_text": "11.4 kHz",
            "data_source_line_rate": "official_ned_distributor_spec",
            "note": "NED SU2025GIG: 11.4 kHz (opticks/extechnology; SU2025 class)",
        },
        "SUi7440": {
            "line_rate_khz": 5.2,
            "line_rate_text": "5.2 kHz",
            "data_source_line_rate": "ned_catalog_su_series",
            "note": "NED SUi7440 catalog Line Rate 5.20 kHz",
        },
        "SUi7450T2": {
            "line_rate_khz": 12.5,
            "line_rate_text": "12.5 kHz",
            "data_source_line_rate": "ned_catalog_su_series",
            "note": "NED SUi7450T2 catalog Line Rate 12.50 kHz",
        },
    },
    "hamamatsu_linescan_cameras.json": {
        # 0.4 mm element pitch; line_rate_kHz = (m/min * 1000/60) / 0.4 / 1000
        # C14300: max 200 m/min → 8.333 kHz; C14960/C11800: max 100 m/min → 4.167 kHz
        "C11800-08": {
            "line_rate_khz": 4.167,
            "line_rate_text": "4.167 kHz est (100 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C11800 dual-energy: 4–100 m/min, 0.4 mm pitch → max ~4.17 kHz",
        },
        "C11800-09": {
            "line_rate_khz": 4.167,
            "line_rate_text": "4.167 kHz est (100 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C11800 dual-energy: 4–100 m/min, 0.4 mm pitch → max ~4.17 kHz",
        },
        "C14300-05U": {
            "line_rate_khz": 8.333,
            "line_rate_text": "8.333 kHz est (200 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14300 datasheet: 4–200 m/min, 0.4 mm pitch → max ~8.33 kHz",
        },
        "C14300-08U": {
            "line_rate_khz": 8.333,
            "line_rate_text": "8.333 kHz est (200 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14300 datasheet: 4–200 m/min, 0.4 mm pitch → max ~8.33 kHz",
        },
        "C14300-12U": {
            "line_rate_khz": 8.333,
            "line_rate_text": "8.333 kHz est (200 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14300 datasheet: 4–200 m/min, 0.4 mm pitch → max ~8.33 kHz",
        },
        "C14960-14C": {
            "line_rate_khz": 4.167,
            "line_rate_text": "4.167 kHz est (100 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14960 datasheet: 4–100 m/min, 0.4 mm pitch → max ~4.17 kHz",
        },
        "C14960-16C": {
            "line_rate_khz": 4.167,
            "line_rate_text": "4.167 kHz est (100 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14960 datasheet: 4–100 m/min, 0.4 mm pitch → max ~4.17 kHz",
        },
        "C14960-18C": {
            "line_rate_khz": 4.167,
            "line_rate_text": "4.167 kHz est (100 m/min max / 0.4 mm pitch)",
            "data_source_line_rate": "hamamatsu_line_speed_to_khz",
            "pixel_um": 400.0,
            "note": "Hamamatsu C14960 datasheet: 4–100 m/min, 0.4 mm pitch → max ~4.17 kHz",
        },
    },
    "inovance_linescan_cameras.json": {
        # ICX* are iRayple OEM channel; ICX081GM official page lists 13000 Hz
        "ICX081GM": {
            "line_rate_khz": 13.0,
            "line_rate_text": "13 kHz (13000 Hz @ 8192)",
            "data_source_line_rate": "official_inovance_iv_product",
            "note": "汇川 ICX081GM 产品页 行频 13000 Hz; 华睿 OEM GigE 8K class",
        },
        "ICX042GM": {
            "line_rate_khz": 28.0,
            "line_rate_text": "28 kHz peer (iRayple L5042MG141 / GigE 4K class)",
            "data_source_line_rate": "peer_irayple_l5042_gige_4k",
            "note": "汇川 ICX042GM 华睿OEM 4K GigE; peer 华睿 L5042MG141=28 kHz",
        },
        "ICX042GC": {
            "line_rate_khz": 28.0,
            "line_rate_text": "28 kHz peer (iRayple color GigE 4K class)",
            "data_source_line_rate": "peer_irayple_l504_gige_4k",
            "note": "汇川 ICX042GC 华睿OEM 4K color GigE; peer L504x GigE ~28 kHz",
        },
        "ICX081KM": {
            "line_rate_khz": 80.0,
            "line_rate_text": "80 kHz peer (iRayple L5082MK170 CL 8K)",
            "data_source_line_rate": "peer_irayple_l5082mk170",
            "note": "汇川 ICX081KM 华睿OEM 8K CL; peer L5082MK170=80 kHz",
        },
        # 和谦 OEM; no public rate — peer by res×interface class (leave as soft peer)
        "HC-CAM-14-XB-8S": {
            "line_rate_khz": 13.0,
            "line_rate_text": "13 kHz peer (8K GigE/economy class; interface unknown)",
            "data_source_line_rate": "peer_8k_gige_class",
            "note": "汇川 HC-CAM-14-XB-8S 和谦OEM 8K; no public rate — peer ~13 kHz (GigE 8K class)",
        },
        "HC-CAM-14-XB-16S": {
            "line_rate_khz": 50.0,
            "line_rate_text": "50 kHz peer (16K CL mono class L5162MK170)",
            "data_source_line_rate": "peer_16k_cl_class",
            "note": "汇川 HC-CAM-14-XB-16S 和谦OEM 16K; no public rate — peer L5162MK170=50 kHz",
        },
    },
    "opt_linescan_cameras.json": {
        "OPT-CL1-C4-XG3-02": {
            "line_rate_khz": 96.0,
            "line_rate_text": "96 kHz (peer OPT-CL1-C4-XG3-01 same res/iface)",
            "data_source_line_rate": "peer_opt_cl1_c4_xg3_01",
            "note": "OPT-CL1-C4-XG3-02 missing rate; twin C4-XG3-01 @ 4096x3 10GigE = 96 kHz",
        },
        "OPT-CL1-M8-L3-02": {
            "line_rate_khz": 100.0,
            "line_rate_text": "100 kHz (peer OPT-CL1-M8-L3-01 same res/iface)",
            "data_source_line_rate": "peer_opt_cl1_m8_l3_01",
            "note": "OPT-CL1-M8-L3-02 missing rate; twin M8-L3-01 @ 8192x1 CL = 100 kHz",
        },
    },
    "nip_linescan_cameras.json": {
        # Model encoding 1K31 ≈ 31 kHz; confirmed by TAMINO HK1024L31 / JH1025-L31 = 31.25 kHz
        "THK1K31CSW0": {
            "line_rate_khz": 31.25,
            "line_rate_text": "31.25 kHz",
            "data_source_line_rate": "tamino_hk1024l31_class",
            "note": "NIP THK1K31CSW0 TAMINO 1K SWIR; peer/class HK1024L31 / JH1025-L31 = 31.25 kHz",
        },
    },
    "hikrobot_cameras.json": {
        # Official distributor spec sheet (microvision.com.tw)
        "MV-CI010-GS-NN": {
            "line_rate_khz": 15.0,
            "line_rate_text": "15 kHz @ 1024x1 Mono8",
            "scan_type": "line-scan",
            "data_source_line_rate": "official_hik_ci010_distributor_spec",
            "note": "海康 MV-CI010-GS-NN 最大行频 15 kHz @1024x1 Mono8 (佳微规格表)",
        },
    },
}


def apply_file(fname: str, model_map: dict[str, dict]) -> int:
    path = CLEAN / fname
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = 0
    for r in rows:
        m = r.get("model") or ""
        patch = model_map.get(m)
        if not patch:
            continue
        old = r.get("line_rate_khz")
        note = patch.pop("note", None)
        for k, v in patch.items():
            r[k] = v
        if note:
            prev = r.get("remark") or ""
            if "line_rate_fill" not in prev:
                r["remark"] = (
                    f"{prev} | line_rate_fill: {old} -> {r.get('line_rate_khz')}; {note}"
                ).strip(" |")
        n += 1
        print(f"  {m}: {old} -> {r.get('line_rate_khz')}")
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"[done] {fname} filled={n}")
    return n


def main() -> None:
    total = 0
    for fname, mmap in FIXES.items():
        print(f"=== {fname} ===")
        total += apply_file(fname, copy.deepcopy(mmap))
    print(f"TOTAL line_rate filled={total}")


if __name__ == "__main__":
    main()
