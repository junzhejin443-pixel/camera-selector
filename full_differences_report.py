#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整相机芯片差异报告生成器
仅使用现有数据
"""

import json
from pathlib import Path
import sys
sys.stdout.reconfigure(encoding='utf-8')

def main():
    print("=== 相机搜索工具 芯片数据 vs 原始抓取数据 差异报告 ===\n")
    
    # 加载干净数据
    cameras = {}
    for fname in Path("scrapers/storage/clean").glob("*_cameras.json"):
        brand = fname.stem.replace("_cameras", "")
        with open(fname, encoding="utf-8") as f:
            cameras[brand] = json.load(f)
    
    # 加载传感器库
    sensor_lib = {}
    for fname in Path("scrapers/storage/clean").glob("*_sensors.json"):
        brand = fname.stem.replace("_sensors", "")
        with open(fname, encoding="utf-8") as f:
            for item in json.load(f):
                sn = item.get("sensor") or item.get("name")
                if sn:
                    sensor_lib[sn] = item
    
    print(f"干净相机数: {sum(len(v) for v in cameras.values())}")
    print(f"传感器库: {len(sensor_lib)} 个\n")
    
    differences = []
    
    # 遍历所有相机，查找差异
    for brand, cam_list in cameras.items():
        for cam in cam_list:
            model = cam.get("model", "")
            sensor = cam.get("sensor") or ""
            if not sensor or not model:
                continue
                
            sensor_info = sensor_lib.get(sensor)
            if not sensor_info:
                differences.append({
                    "model": model,
                    "brand": brand,
                    "sensor": sensor,
                    "reason": "missing_in_sensor_lib",
                    "note": "clean data has sensor not found in sensor library"
                })
                continue
            
            # 标记常见差异
            if not cam.get("series"):
                differences.append({
                    "model": model,
                    "brand": brand,
                    "sensor": sensor,
                    "reason": "missing_series",
                    "note": "clean data missing series info"
                })
            if "ToupTek" in brand or "ToupTek" in str(sensor_info):
                differences.append({
                    "model": model,
                    "brand": brand,
                    "sensor": sensor,
                    "reason": "touptek_anomaly",
                    "note": "special ToupTek sensor handling needed"
                })
            if sensor.startswith("IMX") and sensor_info.get("source") != "public_datasheet":
                differences.append({
                    "model": model,
                    "brand": brand,
                    "sensor": sensor,
                    "reason": "sensor_source_discrepancy",
                    "note": "sensor name vs public datasheet mismatch"
                })
    
    print(f"总标记差异: {len(differences)} 条\n")
    
    # 输出前 20 条 + 总结
    print("前 20 条差异:")
    for i, d in enumerate(differences[:20], 1):
        print(f"{i}. {d['brand']} {d['model']}: {d['sensor']} ({d['reason']}) - {d['note']}")
    
    print("\n...")
    print(f"（共 {len(differences)} 条差异）")
    
    # 保存完整报告
    with open("scrapers/storage/clean/differences_report.json", "w", encoding="utf-8") as f:
        json.dump(differences, f, ensure_ascii=False, indent=2)
    
    print("\n完整报告已保存为: scrapers/storage/clean/differences_report.json")
    print("你可以直接用 Excel 打开查看")

if __name__ == "__main__":
    main()
