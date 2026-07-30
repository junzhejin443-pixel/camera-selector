# 大华 / 华睿（iRAYPLE）面阵爬数方案

大华机器视觉品牌为 **华睿科技 iRAYPLE**：https://www.irayple.com

## API

| 接口 | 用途 |
|------|------|
| `/api/cn/vision/firstClassification?id=9` | 视觉一级：面阵 nav_id=**106**、线阵 115… |
| `/api/cn/vision/childClassification?id=106` | 面阵子系列 APro/AE/AX/AB/A |
| `/api/cn/vision/productListNew?id=106&page=N` | 面阵全量列表（约 432） |

列表字段由 `list_show` 定义：分辨率/帧率/接口/传感器/像元/黑白彩色。

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.dahua.adapter
```

---

## 线阵

| 接口 | 用途 |
|------|------|
| `productListNew?id=115` | **线阵全量**（约 38 款 L 系列） |
| `productListNew?id=117` | L 系列线阵相机子集 |
| `childClassification?id=115` | 子导航：L系列 / 车检器 |

列表字段：`分辨率` · `行频` · `接口` · `像元` · `黑白/彩色`（无传感器 PN）

```bash
python -m scrapers.brands.dahua.adapter_linescan
python -m scrapers.brands.dahua.adapter_linescan --from-cache
python -m scrapers.brands.dahua.adapter_linescan --nav-id 117
```

输出（**不覆盖**面阵）：

- `dahua_linescan_cameras.{json,csv,xlsx}`
- 桌面：`大华_线阵相机列表.xlsx`
