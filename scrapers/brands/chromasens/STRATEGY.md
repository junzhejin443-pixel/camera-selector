# Chromasens 线阵策略

## 品牌

**Chromasens**（现属 Allied Vision 线扫产品线）  
用户输入 `CHROMASENSE` 即本品牌。

官网线扫：https://www.alliedvision.com/en/products/line-scan-cameras

系列：allPIXA evo / neo / pro / wave / SWIR、chromaPIXA、3DPIXA

## 数据源

各系列页 JSON API：

```
https://www.alliedvision.com/en/products/line-scan-cameras/<family>/cameradata
```

字段：`model`, `resolutionH/V`, `lineRateSearch` (kHz), `interface`, `chroma`, `pixelSize`, `productFamilyName`, `spectrum`

## 命令

```bash
python -m scrapers.brands.chromasens.adapter_linescan
python -m scrapers.brands.chromasens.adapter_linescan --from-cache
```

## 输出

- `chromasens_linescan_cameras.{json,csv,xlsx}`
- 桌面：`Chromasens_线阵相机列表.xlsx`
