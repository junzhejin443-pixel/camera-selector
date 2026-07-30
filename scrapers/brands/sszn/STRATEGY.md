# 深视智能 SinceVision（SSZN）策略

## 品牌

**深圳市深视智能科技股份有限公司**（深视智能 / SinceVision / SSZN）  
官网：https://www.cnsszn.com/  
英文：https://www.sincevision.com/

产品：高速相机、sCMOS 科学相机、3D 激光轮廓传感器（本适配器以**相机**为主）。

## 范围

| 类目 | 路径 |
|------|------|
| 超高速系列 | `/scientific-imaging/high-speed-camera/ultra-high-speed-series` |
| 高速高清 | `.../high-speed-hd-series` |
| 超高清 | `.../ultra-hd-series` |
| MINI | `.../mini-series` |
| 精灵 SH2 | `.../sh2-series` |
| 实时传输 SHS | `.../shs-series` |
| AIR | `.../air-series` |
| Solis sCMOS | `/scientific-imaging/scoms-camera/solis-series-products` |

排除：纯工业传感器（点激光/光谱共焦等）除非用户另要求。

## 命令

```bash
python -m scrapers.brands.sszn.adapter
python -m scrapers.brands.sszn.adapter --from-cache
```

## 输出

- `sszn_cameras.{json,csv,xlsx}`
- 桌面：`深视智能_相机列表.xlsx`
