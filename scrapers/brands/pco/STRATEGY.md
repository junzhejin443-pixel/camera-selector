# PCO 面阵相机策略

## 品牌

PCO AG → **Excelitas Technologies**（科学/高速/工业相机）。  
官网入口：https://www.pco-tech.com/ → 产品页在 https://www.excelitas.com/

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| 分类页 | `product-category/{scientific,high-speed,industrial,intensified}-cameras`、`/product-category/pco` |
| 站内搜索 | `/search?keys=pco...`（补全 edge/panda/dicam 等） |
| 详情规格表 | `/product/pco*` → `.field--name-field-specifications` 表格 |

对比表 `面阵对比分析表0531.xlsx` **无 PCO 行**，完全依赖官网。

## 排除

- 线扫 / TDI：`pco.horizon*`
- 附件 / 软件 / 在线工具 / HSR 记录仪 / FLIM / Scheimpflug adapter
- 固件 / PDF 直链

## 系列（面阵）

| 系列 | 说明 |
|------|------|
| edge | sCMOS 科学相机（含 bi / DS / LT） |
| panda | sCMOS 紧凑科学（若在售） |
| dimax | 高速（ST / CS / DS） |
| pixelfly | 工业/入门 sCMOS、USB、SWIR |
| dicam | 像增强（intensified） |
| ultraviolet | UV 相机（若在售） |

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.pco._discover          # 可选：只刷新 URL
python -m scrapers.brands.pco.adapter            # 用缓存 URL 抓详情
python -m scrapers.brands.pco.adapter --refresh-urls
```

## 输出

- `scrapers/storage/clean/pco_cameras.{json,csv,xlsx}`
- 桌面：`PCO_面阵相机列表.xlsx`
- raw：`scrapers/storage/raw/pco/detail_*.html`、`product_urls.json`

## 字段注意

- 官网多为 **Sensor type=sCMOS**，不一定给芯片 PN → `sensor` 常为空，`sensor_raw` 保留类型
- 接口常见 **CLHS / GigE / USB**
- DS = double shutter；bi = back-illuminated
