# OPTRONIS 面阵相机策略

## 品牌

Optronis GmbH — 高速 Machine Vision（CoaXPress / CoF）。  
官网：https://optronis.com/

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 总览对比表 | `https://optronis.com/en/machine-vision-2/` |
| 系列页 | CyclonePlus / CycloneFiber / Cyclone productcategories |
| 详情 | `/en/products/{slug}/` 规格表 + Article M/C |

当前在售以 **Cyclone / CyclonePlus / CycloneFiber** 为主（约 19 基础型号 × 黑白/彩色）。

## 离线

0531 有 OPTRONIS 34 行（含 **CP70/CP80/CP90** CamPerform 等可能停产型号）。  
**默认不用**；可用 `--include-offline-legacy` 合并 CP 系列。

## 命令

```bash
python -m scrapers.brands.optronis.adapter
python -m scrapers.brands.optronis.adapter --include-offline-legacy
```

## 输出

- `optronis_cameras.*` / `optronis_sensors.*`
- 桌面：`OPTRONIS_面阵相机列表.xlsx`
