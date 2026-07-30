# Andor（Oxford Instruments）科学面阵相机策略

## 品牌

Andor Technology — Oxford Instruments Group  
官网：https://andor.oxinst.com/

科学 EMCCD / sCMOS / CCD / 增强 / SWIR 等（非产线工业面阵大厂）。

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 系列产品页 | `/products/scmos-camera-series/{sona,marana,cb2,zl41-...}` |
| EMCCD | `/products/ixon-emccd-camera-series/...` |
| iStar 等 | `/products/intensified-camera-series/...` |

规格多在 **对比表**（型号为列，或 Key Specs 表）。

## 收录范围

面阵成像：Sona、Marana、ZL41、CB2、Zyla-HF、iXon、iStar sCMOS 等。  

默认 **排除**（可用参数打开）：
- 纯光谱相机 Newton / iDus（分光专用）
- 系统级显微镜整机 BC43
- 软件 / SRRF 插件页

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.andor.adapter
```

## 输出

- `scrapers/storage/clean/andor_cameras.{json,csv,xlsx}`
- `andor_sensors.*`
- 桌面：`Andor_面阵相机列表.xlsx`
