# TELI (Toshiba Teli) 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 工业相机总览 | https://www.toshiba-teli.co.jp/en/products/industrial-camera/index.htm |
| 产品详情 | `.../usb-camera-*.htm` / `gige-camera-*.htm` / `cameralink-*.htm` / `coaxpress-*.htm` |
| Lineup chart | https://www.toshiba-teli.co.jp/en/products/industrial-camera/camera-lineup-chart.htm |

详情页为多列规格表（同系列 Mono/Color 变体）。

## 系列

| 前缀 | 接口 | 说明 |
|------|------|------|
| BU | USB3 | 紧凑 USB3 Vision |
| DU | USB3 | 高性能 USB3 |
| DDU | Dual USB3 | 双口 USB3 |
| F*-U10 | USB10 | 10Gbps USB |
| BG | GigE | GigE Vision |
| BC / CSC | CL | Camera Link |
| EX | CXP | CoaXPress 2.0 |

## 命令

```bash
python -m scrapers.brands.teli.adapter
python -m scrapers.brands.teli.adapter --include-offline
```

## 输出

- `teli_cameras.*` / `teli_sensors.*`
- 桌面：`TELI_面阵相机列表.xlsx`

---

## 线阵（结论：无独立产品线 · 不产出 `*_linescan_*`）

**调查日期：2026-07-19**

| 问题 | 结论 |
|------|------|
| 是否有独立工业线扫/TDI 系列？ | **否** |
| 官网 Machine Vision Camera 入口 | 仅 **面阵**：CXP EX / Dual USB3 DDU / USB3 BU·DU·F / GigE BG / Camera Link BC·CSC |
| Lineup chart | 全表为 MP 分辨率 × 接口矩阵，**无** 2K/4K/8K 线扫或 kHz 线频类产品 |
| 公开检索 | 无当前在售 Teli 专用线阵/TDI SKU 族（非历史停产档案） |

### 决策

- **不创建** `teli_linescan_cameras.*` / `adapter_linescan.py`
- 面阵已覆盖：`teli_cameras.*`（约 128 款）
- 线扫需求请选 Basler racer、DALSA Linea、JAI Sweep、NED、Vieworks VT 等专用线阵品牌

### 主源（在线可用）

- https://www.toshiba-teli.co.jp/en/products/industrial-camera/index.htm
- https://www.toshiba-teli.co.jp/en/products/industrial-camera/camera-lineup-chart.htm
