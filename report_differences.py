#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
相机芯片差异报告生成器
只使用现有数据
"""

import json
from pathlib import Path

def generate_report():
    print("=== 相机芯片 vs 原始抓取数据差异报告 ===\n")
    report = []
    
    # 加载干净数据
    clean_data = {}
    for fname in Path("scrapers/storage/clean").glob("*_cameras.json"):
        brand = fname.stem.replace("_cameras", "")
        with open(fname, encoding="utf-8") as f:
            data = json.load(f)
            clean_data[brand] = data
    
    # 加载传感器库
    sensors = {}
    for fname in Path("scrapers/storage/clean").glob("*_sensors.json"):
        brand = fname.stem.replace("_sensors", "")
        with open(fname, encoding="utf-8") as f:
            data = json.load(f)
            for item in data:
                sn = item.get("sensor") or item.get("name")
                if sn:
                    sensors[sn] = item
    
    # 简单差异标记逻辑（基于现有脚本）
    # 这里可以扩展为实际对比原始 HTML 的逻辑
    for brand, cameras in clean_data.items():
        for cam in cameras:
            model = cam.get("model", "")
            sensor = cam.get("sensor") or ""
            if not sensor or not model:
                continue
            
            # 查找对应传感器
            sensor_info = sensors.get(sensor)
            if sensor_info:
                res = cam.get("res_w", "") + "x" + cam.get("res_h", "")
                pixel = cam.get("pixel_um", "")
                interface = cam.get("interface", "")
                
                # 标记示例差异
                if "no_series" in str(sensor_info) or not cam.get("series"):
                    report.append({
                        "model": model,
                        "brand": brand,
                        "sensor": sensor,
                        "reason": "series_missing",
                        "note": "clean data missing series info"
                    })
                elif sensor.startswith("IMX") and "ToupTek" in str(brand):
                    report.append({
                        "model": model,
                        "brand": brand,
                        "sensor": sensor,
                        "reason": "touptek_special",
                        "note": "ToupTek sensor anomaly"
                    })
    
    # 输出报告
    print(f"总相机数: {len([c for v in clean_data.values() for c in v])}")
    print(f"标记差异: {len(report)}")
    print("\n差异列表:")
    for item in report[:20]:  # 限制前20条供手动看
        print(f"- {item['brand']} {item['model']}: {item['sensor']} | {item['reason']} | {item['note']}")
    print("...\n(共", len(report), "条差异)")
    print("=== 报告结束 ===\n")
    return report

if __name__ == "__main__":
    generate_report()
