# JAI 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Camera Selection Guide JSON | `GET https://www.jai.com/handlers/csg.json` |

返回 `products` 为 HTML 表格，约 202 行；过滤 **Type = Area Scan** → ~159 台。

列：Product Line, Model, Type, Color/Mono, Spectrum, MP, WxH, Frame rate, Interface, Sensors, Sensor Name, Cell Size。

入口页：https://www.jai.com/products/camera-selection-guide/

## 离线

0531 有 JAI 79 行（大量促销）；**默认不用**。

## 命令

```bash
python -m scrapers.brands.jai.adapter
```

## 输出

- `jai_cameras.*` / `jai_sensors.*`
- 桌面：`JAI_面阵相机列表.xlsx`

---

## 线阵

同一 CSG JSON，过滤 **Type = Line Scan**（约 43 台）。

| 产品线 | 说明 |
|--------|------|
| Sweep Series | 标准 CMOS 线阵 SW-* |
| Sweep+ Series | 三线/彩色线阵 |
| Wave Series | SWIR 等 |

列：Model · Resolution(2K/16K) · Line rate · Interface · Color · Sensor Name · Cell Size

```bash
python -m scrapers.brands.jai.adapter_linescan
python -m scrapers.brands.jai.adapter_linescan --from-cache
```

输出（**不覆盖**面阵）：

- `jai_linescan_cameras.{json,csv,xlsx}`
- 桌面：`JAI_线阵相机列表.xlsx`
