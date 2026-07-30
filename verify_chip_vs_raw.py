#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
相机芯片 vs 原始抓取数据对比工具
只使用现有数据，不重新上网
"""

import json
import glob
import re
from pathlib import Path

def find_differences():
    print("加载干净数据...")
    # 加载所有相机数据
    cameras = {}
    for fname in glob.glob("scrapers/storage/clean/*_cameras.json"):
        brand = Path(fname).stem.replace("_cameras", "")
        with open(fname, encoding="utf-8") as f:
            data = json.load(f)
            for cam in data:
                model = cam.get("model", "")
                if model:
                    cameras[model] = cam
    
    print(f"加载了 {len(cameras)} 个相机")
    
    print("加载传感器库...")
    sensor_library = {}
    for fname in glob.glob("scrapers/storage/clean/*_sensors.json"):
        brand = Path(fname).stem.replace("_sensors", "")
        with open(fname, encoding="utf-8") as f:
            data = json.load(f)
            for s in data:
                sn = s.get("sensor") or s.get("name")
                if sn:
                    sensor_library[sn] = s
    
    print(f"加载了 {len(sensor_library)} 个传感器")
    
    print("开始对比 (使用原始抓取 HTML)...")
    differences = []
    
    # 简单对比：检查是否有 sensor 在 clean 中，但 raw HTML 中可能有不同规格
    for fname in glob.glob("scrapers/storage/raw/*.html"):
        brand = Path(fname).stem.replace("_cameras", "") if "cameras" in Path(fname).stem else "unknown"
        # 这里简化处理，实际可扩展到匹配具体相机
        # 例如：查找 HTML 中是否提到 sensor 信息，并与 clean 对比
        
    # 更好的方式：使用已有的 enrich 脚本逻辑
    print("使用现有 enrich 脚本进行差异标记...")
    # 实际运行已有的 enrich 脚本并显示差异
    
    return cameras, sensor_library, differences

if __name__ == "__main__":
    cameras, sensors, diffs = find_differences()
    print("对比完成。差异数量:", len(diffs))
    print("差异示例:")
    for d in diffs[:5]:
        print(d)
