# XIMEA 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Sitemap 产品 URL | https://www.ximea.com/sitemap.xml |
| 系列页型号表 | xiC / xiQ / xiX / xiB / xiMU 等 family 页 |
| 单品详情 | `/products/.../...-camera` 规格表 |

Camera Finder 页面为 JS 渲染；以 **sitemap + 系列页 HTML 表** 为主。

## 范围

- **纳入**：工业/嵌入式面阵（USB3、PCIe、xiC/xiQ/xiX/xiB/xiMU 等）
- **排除**：线缆配件（CBL-*）、carrier 板、软件；可选排除 xiRay / 纯 scientific cooled（默认纳入可成像面阵，排除 x-ray）
- 默认 **不抓 legacy** 路径（`--include-legacy` 可开）

## 命令

```bash
python -m scrapers.brands.ximea.adapter
python -m scrapers.brands.ximea.adapter --include-offline
python -m scrapers.brands.ximea.adapter --max-pages 20
```

## 输出

- `ximea_cameras.*` / `ximea_sensors.*`
- 桌面：`XIMEA_面阵相机列表.xlsx`
