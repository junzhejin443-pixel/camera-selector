# ARTRAY 面阵相机策略

## 品牌

ARTRAY Co., Ltd.（日本）— 工业/特种成像相机。  
官网 EN：https://artray.co.jp/en/  
产品总览：https://artray.co.jp/en/products/

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 产品系列页 | `/en/products/{slug}.html` 内 HTML 规格表 |
| 说明/CAD 列表 | `/en/download/product-description-cad.html`（型号名交叉校验） |

系列页表格列（因系列略有差异）：

- Model / Type / Pixels / Sensor / Shutter / Optical Size  
- Output Resolution (H)×(V) / Pixel Size / Frame Rate / Interface …

## 排除

- **线扫**：`line-tnir`、`l1024tnir`、型号 `ARTCAM-L*`
- 软件：`SDK`、`option-soft`、`soft-dev`
- 桌面 0531 **无** ARTRAY 行

## 收录范围

面阵（可见光 USB2/3、sCMOS、UV、SWIR/TNIR 面阵、MWIR、RGB-IR、高分辨率、小型/UVC、HD 监视输出等）。  
LWIR 热像（`thermo` / HIKMICRO 贴牌）默认收录并标 `category=LWIR`。

## 最新刷新

| 项 | 值 |
|----|-----|
| 日期 | **2026-07-19** |
| 机型数（去重） | **96**（无 `ARTCAM-L*` 线扫混入） |
| 分类 | Visible 27 / SWIR 26 / NIR 15 / LWIR 12 / UV 5 / sCMOS 3 / High-res 2 / MWIR 2 / RGB-IR 2 / Monitor 1 / X-ray 1 |
| 接口 | USB3 / USB2 / CL / GigE / 10GigE / HD-SDI / UVC（部分机型表无接口列） |
| 数据 | 优先 `series_*.html` 缓存；`--from-cache` |

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.artray.adapter
python -m scrapers.brands.artray.adapter --from-cache
```

## 输出

- `scrapers/storage/clean/artray_cameras.{json,csv,xlsx}`
- `artray_sensors.*`（有传感器型号时）
- 桌面：`ARTRAY_面阵相机列表.xlsx`

---

## 线阵 / InGaAs SWIR line scan（phase 2）

**调查日期：2026-07-19**

ARTRAY 有**专用**近红外 **InGaAs 线阵** 产品（非工业可见光 2K–16K 大户，属特种 SWIR 线扫）：

| 系列页 | URL |
|--------|-----|
| ARTCAM-LTNIR | https://artray.co.jp/en/products/line-tnir.html |
| ARTCAM-L1024TNIR（高速） | https://artray.co.jp/en/products/l1024tnir.html |
| JP 对照 | https://artray.co.jp/products/line-tnir.html |

### 收录型号（官网表 5 款）

| 型号 | 像素 | 像元 μm | 行频 | 传感器商 | 接口 | 卡口 |
|------|------|---------|------|----------|------|------|
| ARTCAM-L256TNIR | 256 | 50×50 | 14000 Hz | Hamamatsu | USB3 | C |
| ARTCAM-L512TNIR | 512 | 25×25 | 8150 Hz | Hamamatsu | USB3 | C |
| ARTCAM-L2048TNIR | 2048 | 12.5×12.5 | 10000 Hz | Xenics | USB3 | C |
| ARTCAM-L1024DTNIR | 1024 | 25×100 | 31446 Hz | Hamamatsu | USB3 | F |
| ARTCAM-L1024DBTNIR | 1024 | 25×25 | 31446 Hz | Hamamatsu | USB3 | F |

波段约 **900/950–1700 nm**；`scan_type=line-scan`，`color=SWIR`。

### 命令

```bash
python -m scrapers.brands.artray.adapter_linescan
python -m scrapers.brands.artray.adapter_linescan --curated-only
python -m scrapers.brands.artray.adapter_linescan --from-cache
```

### 输出（不覆盖面阵）

- `scrapers/storage/clean/artray_linescan_cameras.{json,csv,xlsx}`
- 桌面：`ARTRAY_线阵相机列表.xlsx`
