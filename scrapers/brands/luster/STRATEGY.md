# 凌云光 LUSTER 面阵相机

## 数据源

- 官网：https://www.lusterinc.com/
- WordPress REST API（自有品牌 `brand=170` / `brand-luster`）
  - `area-scan-camera`（主）
  - `high-speed-camera`（SH/SHS 高速）
  - `infrared-camera`（CB 红外）
  - `smart-camera`（ST3000）
  - 可选：`high-speed-res` / `prism-camera`（若挂 LUSTER 品牌）

官网同时代理 JAI / Imperx / Ximea / Andor 等品牌；**本 adapter 只抓 LUSTER 自有机型**（LBAS / LB6000 / CB / SH / ST 等）。

## 规格字段（产品页 `content.rendered` 表格）

| 中文 | 映射 |
|------|------|
| 产品型号 | model |
| 分辨率 | res_w / res_h |
| 帧率 | fps |
| 像元尺寸 | pixel_um |
| 靶面 | optical_format |
| 像素 | mp |
| 快门 | shutter |
| 数据接口 | interface |
| 彩色/黑白 | color |
| 镜头接口 | lens_mount |
| 芯片类型 | sensor_raw（多为 CMOS） |

## 型号展开

- `LBAS-U350-74C/M` → `…-74C` + `…-74M`
- `Color/Mono` 规格表亦拆成两行

## 运行

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.luster.adapter
python -m scrapers.brands.luster.adapter --from-cache
python -m scrapers.brands.luster.adapter --include-ir   # 含红外 CB 系列
```

## 产出

- `scrapers/storage/clean/luster_cameras.{json,csv,xlsx}`
- 桌面 `凌云光_面阵相机列表.xlsx`
