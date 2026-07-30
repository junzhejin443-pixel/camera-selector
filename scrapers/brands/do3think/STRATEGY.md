# 度申科技（Do3think）面阵爬数方案

官网：https://www.do3think.com / https://en.do3think.com

## 数据源

英文站 WooCommerce Store API：

```
GET https://en.do3think.com/wp-json/wc/store/v1/products?category=151&per_page=100
```

`category=151` = Area Scan Cameras（约 32 款公开规格齐全的型号）。

属性字段（attributes）：Model Number、Product Series、Sensor Type、Pixel Size、Optical Size、Resolution、Line Rate、Mono/Color、Data Interface、Lens Mounts 等。

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.do3think.adapter
```

---

## 线阵

```
GET https://en.do3think.com/wp-json/wc/store/v1/products?category=152&per_page=100
```

`category=152` = **Line Scan Cameras**（约 13 款：DSD / DSX / DSG / DSR）。

属性：Model Number、Resolution(2K/8K/16K)、**Line Rate**（区间档如 20K~50K）、Data Interface、Mono/Color、Pixel Size、Lens Mounts。

```bash
python -m scrapers.brands.do3think.adapter_linescan
python -m scrapers.brands.do3think.adapter_linescan --from-cache
```

输出（**不覆盖**面阵）：

- `do3think_linescan_cameras.{json,csv,xlsx}`
- 桌面：`度申_线阵相机列表.xlsx`
