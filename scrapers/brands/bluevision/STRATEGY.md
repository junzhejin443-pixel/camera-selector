# BlueVision（TECHNO HORIZON）策略

## 品牌

**BlueVision** — 现隶属 **TECHNO HORIZON CO., LTD.**（原 BlueVision Ltd., Japan）  
官网：https://www.bluevision.jp/en/

产品：棱镜分光多光谱工业相机（2/3/4 传感器线阵与面阵）、SWIR InGaAs 相机。

## 范围

| 类目 | 说明 |
|------|------|
| Line Scan 4-sensor | RGB+NIR / RGB+SWIR 棱镜线阵 |
| Line Scan 3-sensor | RGB 棱镜线阵（CL / CXP） |
| Line Scan 2-sensor | 偏振 / 双 SWIR |
| Line Scan single | InGaAs SWIR 线扫 |
| Area Scan 2/3-sensor | RGB / Bayer+NIR 棱镜面阵 |
| Area Scan single | SWIR 制冷面阵 |
| Unique | ESD 等特殊相机 |

排除：镜头（BV-L）、光源、纯配件。

## 命令

```bash
python -m scrapers.brands.bluevision.adapter
python -m scrapers.brands.bluevision.adapter --from-cache
python -m scrapers.brands.bluevision.adapter --linescan-only
python -m scrapers.brands.bluevision.adapter --area-only
```

## 输出

- `bluevision_cameras.*`（面阵，13 款）
- `bluevision_linescan_cameras.*`（线阵，14 款）
- 桌面：`BlueVision_面阵相机列表.xlsx` / `BlueVision_线阵相机列表.xlsx`

## 分类

- 主键：面阵 `area_mv` + secondary `special_waveband`；线阵文件 → `linescan`
- **非**真高速（无 kfps 内录定位）

## 数据源

官方 EN 产品页：https://www.bluevision.jp/en/products/camera/  
详情 id 80–200 区间；`--from-cache` 用 `storage/raw/bluevision/all_products.json` + FALLBACK_SPECS。
