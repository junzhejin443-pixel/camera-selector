# Photometrics（Teledyne）科学面阵相机策略

## 品牌

Teledyne Photometrics — 科学 sCMOS / CCD / EMCCD。  
官网入口现并入 Teledyne Vision Solutions：  
https://www.teledynevisionsolutions.com/  
品牌页：`/company/about-teledyne-vision-solutions/teledyne-photometrics/`

（注意：与 **Photonfocus** 不是同一家。）

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 科学相机分类 | `/categories/cameras/scientific-cameras/` |
| 产品页 | `/products/{kinetix,iris,prime-95b,prime-bsi,...}/` |

产品页结构：

1. 概要 KV 表（Sensor Technology、Pixel Size、Interfaces…）  
2. **变体对比表**（Product / MP / FPS / Sensor…）— 优先  
3. 无表时用 `dt`/`dd` 规格（如 Prime BSI Express）

## 产品线（当前在售）

| 系列 | 类型 |
|------|------|
| Kinetix / Kinetix22 | 高速 sCMOS |
| Prime 95B | BSI sCMOS |
| Prime BSI / BSI Express | BSI sCMOS |
| Iris 9 / 15 | 高分辨 sCMOS |
| Retiga E | 制冷 CMOS |
| Retiga CCD Family | CCD（含 MicroPublisher） |
| Evolve | EMCCD（Legacy） |

## 排除

- 线扫 / TDI / 3D / 采集卡 / SDK  
- 其它 Teledyne 品牌（FLIR、DALSA、e2v 工业线等）— 本 adapter 只认 Photometrics 产品 slug  
- 0531 对比表 **无** Photometrics 行

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.photometrics.adapter
```

## 输出

- `scrapers/storage/clean/photometrics_cameras.{json,csv,xlsx}`
- `photometrics_sensors.*`（有芯片 PN 时）
- 桌面：`Photometrics_面阵相机列表.xlsx`
