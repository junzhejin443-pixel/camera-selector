# 微视 (Microview) 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 产品选型（面阵） | https://www.microview.com.cn/index/Project/selection.html?cid=2 |
| 系列列表 | CDF / CDM / CDD / CDZ / CDB 等 `serieslist.html?cid=` |

官网：https://www.microview.com.cn/  
自有 Microview 品牌系列：CDF、CDM、CDD、CDZ、CDB（代理品牌不纳入本品牌库）。

## 系列

| 前缀 | 说明 |
|------|------|
| CDF | USB3 / GigE 等 |
| CDM | 中高端 CL/USB/GigE |
| CDD | GigE 经济型 |
| CDZ | 全国产化 |
| CDB | 新系列 |

型号后缀惯例：`UM/UC` USB mono/color，`GM/GC` GigE，`PGM/PGC` PoE GigE，`CM` Camera Link 等。

## 命令

```bash
python -m scrapers.brands.microview.adapter
python -m scrapers.brands.microview.adapter --include-offline
```

## 输出

- `microview_cameras.*` / `microview_sensors.*`
- 桌面：`微视_面阵相机列表.xlsx`
