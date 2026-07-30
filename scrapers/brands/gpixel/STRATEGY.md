# 长光辰芯 Gpixel 线阵 / TDI 策略

## 范围

Gpixel（**长光辰芯**，长春长光辰芯微电子股份有限公司）是 **CMOS 图像传感器** 厂商，官网无整机相机；本适配器抓 **线阵/TDI 传感器**，供选型对照（传感器型号常出现在各品牌线阵相机规格中）。

> 勿与 **锐芯微**（Brigates，昆山）混淆——那是另一家 CIS 公司。

| 系列 | 说明 |
|------|------|
| GL / GLR | 线扫 CMOS（2K–16K 等） |
| GLT | TDI 线扫 |
| GIR | SWIR 线扫 |

排除：GMAX / GSPRINT / GSENSE / GLUX / GCINE 等面阵与科学系列。

## 数据源

- 列表：`https://www.gpixel.com/en/product_tabulation-1111.html`（GL）  
  `https://www.gpixel.com/en/product_tabulation-1143.html`（GIR）
- 详情：`https://www.gpixel.com/en/pro_details_XXXXX.html`  
  规格在 `.ll` 内 `p.p1`（键）+ `p.p2`（值）

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.gpixel.adapter_linescan
python -m scrapers.brands.gpixel.adapter_linescan --from-cache
```

## 输出

- `scrapers/storage/clean/gpixel_linescan_sensors.{json,csv,xlsx}`（**sensors**，不与相机混用）
- 桌面：`长光辰芯_线阵传感器列表.xlsx`

> 字段 `product_kind=sensor`；输出文件名用 `*_sensors`，勿写入相机汇总。
