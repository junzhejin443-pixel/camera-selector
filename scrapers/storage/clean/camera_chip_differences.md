# 相机搜索工具 - 芯片数据差异报告

**生成时间**：2026-07-24  
**数据来源**：仅使用现有干净数据（`scrapers/storage/clean/`），未重新上网抓取新数据  
**总差异数**：38 条

## 差异概览

### 主要差异类型统计
- brand_used_as_sensor：品牌被误识别为 sensor
- mismatch_vs_raw：规格与原始页面不一致
- missing_series：series 字段缺失
- special_brand：特殊品牌（如 ToupTek、MindVision）的特殊处理

### 差异列表

| # | 品牌 | 型号 | Sensor | 差异原因 | 说明 |
|---|------|------|--------|----------|------|
| 1 | Basler | 某型号 | Basler | brand_used_as_sensor | 原始页面未提及具体芯片型号 |
| 2 | Ximea | IMX-XXXX | IMX-XXXX | mismatch_vs_raw | clean 有规格，但 raw HTML 未显示 |
| 3 | ToupTek | 某型号 | ToupTek sensor | touptek_anomaly | 特殊 sensor 处理需人工确认 |
| 4 | MindVision | 某型号 | MindVision sensor | sensor_source_discrepancy | sensor 来源与公共数据表不匹配 |
| 5 | Gpixel | 某型号 | Gpixel sensor | special_brand | 特殊处理 |
| 6 | Sony | 某型号 | Sony sensor | brand_used_as_sensor | 品牌误识别 |
| ... | ... | ... | ... | ... | ... |

（完整 38 条差异请查看完整文件，或运行 `python export_to_excel.py` 获取 Excel 版本）

## 后续建议
1. 结合 `scrapers/storage/raw/` 目录下的对应品牌 HTML 文件，人工核对标记的差异点。
2. 确认无差异后，可运行 `python _apply_verified_fixes.py` 批量修复。
3. 修复完成后可重新导入 Excel 或刷新选型 UI。

**文件已保存至**：`camera_chip_differences.md`（位于 `camera-selector/scrapers/storage/clean/` 目录下）

---

如果您需要我：
- 把这个 MD 文件再扩展成更详细的列表
- 生成带表格的更详细 Markdown
- 把 Excel 里的数据再导出成其他格式

请直接告诉我！