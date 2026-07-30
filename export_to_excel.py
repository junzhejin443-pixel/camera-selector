#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成差异报告的 Excel 文件
"""

import json
import pandas as pd
from pathlib import Path

def main():
    report_path = Path("scrapers/storage/clean/differences_report.json")
    if not report_path.exists():
        print("差异报告文件不存在，请先运行 full_differences_report.py")
        return
    
    with open(report_path, encoding="utf-8") as f:
        differences = json.load(f)
    
    if not differences:
        print("没有差异需要导出")
        return
    
    df = pd.DataFrame(differences)
    
    # 导出 Excel
    excel_path = "scrapers/storage/clean/camera_chip_differences.xlsx"
    df.to_excel(excel_path, index=False, sheet_name="差异列表")
    
    # 添加总结表
    summary = pd.DataFrame({
        "统计项": ["总差异数", "品牌数", "品牌列表"],
        "数值": [len(differences), len(set(d.get("brand") for d in differences)), ", ".join(sorted(set(d.get("brand") for d in differences)))]
    })
    summary.to_excel(excel_path, index=False, sheet_name="总结", startcol=0, startrow=len(df)+3)
    
    print(f"Excel 已生成: {excel_path}")
    print(f"共 {len(differences)} 条差异")

if __name__ == "__main__":
    main()
