# 迈德威视（MindVision）面阵爬数方案

官网：https://www.mindvision.com.cn

## 数据源

- WP 分类 **常规面阵工业相机** `categories=24`（约 296 篇产品文）
- 列表：`/wp-json/wp/v2/posts?categories=24&_fields=id,link,title`
- 详情：产品页 HTML 参数表（型号/分辨率/像元/接口/光学尺寸…）

站点偶发超时，适配器内置重试。

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.mindvision.adapter
# 试跑
python -m scrapers.brands.mindvision.adapter --max-pages 2 --per-page 10
```

---

## 线阵

| 分类 ID | 名称 |
|---------|------|
| **25** | 线阵工业相机（父） |
| 58 | 千兆网线阵 |
| 59 | 万兆网线阵 |
| 60 | 256TDI 万兆网线阵 |
| 131 | CXP 高速线阵 |
| 133 | 光口线阵 |
| **129** | 红外线扫相机 |

详情页参数：`table` 或 `div.item`（型号/有效像素/像元/数据接口/最大行频…）。

```bash
python -m scrapers.brands.mindvision.adapter_linescan
python -m scrapers.brands.mindvision.adapter_linescan --from-cache
python -m scrapers.brands.mindvision.adapter_linescan --max-posts 5
```

输出（**不覆盖**面阵）：

- `mindvision_linescan_cameras.{json,csv,xlsx}`
- 桌面：`迈德威视_线阵相机列表.xlsx`
