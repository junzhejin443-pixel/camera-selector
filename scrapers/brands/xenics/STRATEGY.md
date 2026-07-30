# Xenics（Exosens）SWIR 相机策略

## 品牌

Xenics（比利时，现属 **Exosens** 集团）— InGaAs **SWIR** 面阵与线阵相机。  
官网产品入口：https://www.exosens.com/products/  
（独立域 `xenics.com` 可能 DNS 不可达，以 Exosens 为准。）

软件：Xeneth。

## 面阵（area）

| 系列 | 典型分辨率 | 像元 | 接口 | 说明 |
|------|------------|------|------|------|
| Bobcat / Bobcat+ | 320×256 / 640×512 | 20 µm | CL / GigE / USB3 | 工业入门 SWIR；含 TE0/WL/Gated/vSWIR |
| Wildcat / Wildcat+ | 640×512 / 1280×1024 | 20 / 5 µm | CL / USB3 | 高分辨/高灵敏 |
| Cheetah / Cheetah+ | 640×512 | 20 µm | CL / CXP | 高速面阵至 ~1700 Hz |

波段典型 **900–1700 nm**；部分 vSWIR 至 **400/500–1700 nm**。

### 输出

- `xenics_cameras.{json,csv,xlsx}`
- 桌面：`Xenics_面阵相机列表.xlsx`

```bash
python -m scrapers.brands.xenics.adapter
python -m scrapers.brands.xenics.adapter --curated-only
```

## 线阵（linescan）

| 系列 | 像素 | 像元 | 行频 | 接口 |
|------|------|------|------|------|
| **Lynx** SQ/R | 512 / 1024 / 2048 | SQ 25 或 12.5 µm；R 12.5 µm | 至 40 kHz | CL / GigE |
| **Manx** SQ/R | 512 / 1024 / 2048 | SQ 12.5×12.5；R 12.5×250 µm | 至 128/256 kHz | CXP |

波段 **900–1700 nm**。

### 输出

- `xenics_linescan_cameras.{json,csv,xlsx}`
- 桌面：`Xenics_线阵相机列表.xlsx`

```bash
python -m scrapers.brands.xenics.adapter_linescan
python -m scrapers.brands.xenics.adapter_linescan --curated-only
```

## 数据策略

Phase 1：**curated** 自 Exosens 产品页 Technical Information + Product Selector Guide（2026-07）。  
不收录：Telops 热像、纯传感器模组 XSL/XSW（可后续单列）、光谱仪 SPIR/VSR。

## 分类建议

- 主键：`area_mv` / `linescan` + secondary `special_waveband`（SWIR）
- `color` / `color_zh` = SWIR
