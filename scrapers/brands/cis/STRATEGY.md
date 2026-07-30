# CIS 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 产品列表 | https://www.ciscorp.co.jp/en/product/camera |
| 产品详情 | https://www.ciscorp.co.jp/en/product/camera/{slug} |

列表页卡片 + 详情页规格表（多列：M/R/HS 等变体同页）。

## 范围

- **纳入**：`VCC-*` 工业面阵（CXP / CL / USB / GigE / CoF 等）
- **排除**：`DCC-*` 广播/PoV、`SCM-*` 智能/ToF 模组、线扫（若出现）

## 命令

```bash
python -m scrapers.brands.cis.adapter
python -m scrapers.brands.cis.adapter --include-offline
python -m scrapers.brands.cis.adapter --max-pages 15   # debug
```

## 输出

- `cis_cameras.*` / `cis_sensors.*`
- 桌面：`CIS_面阵相机列表.xlsx`
