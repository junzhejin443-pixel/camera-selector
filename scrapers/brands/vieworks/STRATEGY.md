# Vieworks 面阵相机策略

## 主数据源（在线）

| 来源 | URL | 说明 |
|------|-----|------|
| Camera Finder | `POST /camera/finder_result` `camera_type=1` | 面阵全量列表 HTML 片段 |
| 系列页（补分辨率） | `/en/camera/area_scan/{VC,VN,VNP,VP,VQ,VX,VZ}_series` | Model / Resolution(WxH) / Sensor… |

入口：https://vision.vieworks.com/en/camera/finder  

Finder 字段：Model, Resolution(MP), Frame Rate, Interface, Color, Pixel Size, Optical Size, Sensor Model, Technology.

## 离线

0531 有 Vieworks ~139 行；**默认不用**。仅 `--allow-offline` 且 API 失败时可选。

## 命令

```bash
python -m scrapers.brands.vieworks.adapter
```

## 输出

- `vieworks_cameras.*` / `vieworks_sensors.*`
- 桌面：`Vieworks_面阵相机列表.xlsx`

---

## 线阵 / TDI

| camera_type | 系列 | 说明 |
|-------------|------|------|
| **2** | VT / VTS / VTC | Hybrid TDI 线阵 |
| **3** | VL | CMOS 线阵 |

Finder 列：Model · Resolution(8k/16k…) · Line Rate · Interface · Sensor Type(实为 Mono/Color) · Pixel Size · Sensor Model

```bash
python -m scrapers.brands.vieworks.adapter_linescan
python -m scrapers.brands.vieworks.adapter_linescan --from-cache
python -m scrapers.brands.vieworks.adapter_linescan --tdi-only
python -m scrapers.brands.vieworks.adapter_linescan --line-only
```

输出（**不覆盖**面阵）：

- `vieworks_linescan_cameras.{json,csv,xlsx}`
- 桌面：`Vieworks_线阵相机列表.xlsx`
