# 图谱光电 ToupTek 策略

## 品牌

**杭州图谱光电科技有限公司**（ToupTek Photonics）  
官网：https://www.touptekphotonics.com.cn/

勿与福州**鑫图 Tucsen**、长春**长光辰芯 Gpixel** 混淆。

## 范围

| 类目 | 路径 | family |
|------|------|--------|
| 显微成像 | `/Microscopy/` | 显微成像 |
| 微光制冷 | `/Low-Light/` | 微光制冷 |
| 科学 sCMOS | `/sCMOS/` | 科学sCMOS |
| 科学 sCCD | `/sCCD/` | 科学sCCD |
| NIR-II | `/sNIRII/` | NIR-II |
| SWIR | `/SWIR/` | 短波红外 |
| 工业/分析 | `/Industry/` | 工业分析 |
| 多接口 HDMI | `/Multi-Iface/` | 多接口HDMI |
| 自动对焦 | `/Autofocus/` | 自动对焦 |
| 一体机 | `/One/` | 一体机 |

排除：适配器/镜头/支架/光源等配件页。

## 命令

```bash
python -m scrapers.brands.touptek.adapter
python -m scrapers.brands.touptek.adapter --from-cache
python -m scrapers.brands.touptek.adapter --microscopy-only
```

## 输出

- `touptek_cameras.{json,csv,xlsx}`
- 桌面：`图谱光电_相机列表.xlsx`
