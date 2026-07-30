# 鑫图光电（Tucsen）面阵相机策略

## 品牌

福州鑫图光电有限公司 — **Tucsen**  
中文站：https://www.tucsen.net/  
英文站：https://www.tucsen.com/

科学 sCMOS / CMOS / 显微相机（Dhyana、TrueChrome、MIchrome、GT 等）。

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 产品总览 | `/products/`、`/high-sensitivity-products/`、`/cooled-cmos/` |
| 选型工具分页 | `/products-selector/`、`/products-selector/page/N/` |
| 详情规格 | 产品页 `li.pg_specifica_item`（`键: 值`） |

## 系列

| 系列 | 说明 |
|------|------|
| Dhyana | 科学 sCMOS（含 BSI / 大靶面 / 高速） |
| TrueChrome | 显微彩色相机 |
| MIchrome | 显微 CMOS |
| GT | 入门/通用型号 |

## 排除（面阵适配器）

- **TDI 线扫** → 走 `adapter_linescan.py`  
- 软件 / SDK / 文章 / 市场页  
- 0531 对比表 **无** 鑫图行

## 线阵 / TDI

入口：https://www.tucsen.net/tdi/

| 系列 | 型号 | 分辨率 | 线频 | 接口 |
|------|------|--------|------|------|
| Gemini LT | G8KTDILT-*-CXP ×3 | 8208 × 256 TDI | 500 kHz | CXP12×4 |
| Gemini | 8KTDI | 8208 × 256 | **1 MHz** | 100G CoF |
| Gemini | 16KTDI | 16416 × 256 | 500 kHz | 100G CoF |
| Dhyana | 9KTDI | 9072 × 256 | 510 kHz | CXP 2.0 |
| Dhyana | 9KTDI Pro | 9072 × 256 | 600 kHz | CoF QSFP+ |

技术：BSI sCMOS TDI，5 µm，黑白，UV–NIR。

## 命令

```bash
# 面阵科学/显微
python -m scrapers.brands.tucsen.adapter

# 线阵 TDI
python -m scrapers.brands.tucsen.adapter_linescan
python -m scrapers.brands.tucsen.adapter_linescan --from-cache
```

## 输出

- 面阵：`tucsen_cameras.*` + 桌面 `鑫图_Tucsen_面阵相机列表.xlsx`
- 线阵：`tucsen_linescan_cameras.*` + 桌面 `鑫图_Tucsen_线阵相机列表.xlsx`

分类：线阵文件 → `linescan`；技术偏科学弱光 TDI，可 secondary `scientific_subset`。
