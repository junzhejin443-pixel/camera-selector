# AVT (Allied Vision) 面阵相机策略

## 主数据源（默认）

| 来源 | URL | 说明 |
|------|-----|------|
| 官网 Camera Selector API | `GET /en/products/area-scan-cameras/camera-selector-area-scan/cameradata` | JSON，`cameras[]` ≈690；过滤 `sensorType=area-scan` |

页面入口：  
https://www.alliedvision.com/en/products/area-scan-cameras/camera-selector-area-scan  

HTML 中：`#camera-selector-app data-api-url=".../cameradata"`。

**不含**：促销 / 库存。官网选型器即当前在售/目录机型（含 SVS-Vistek 并入后的 EXO/FXO/HR 等）。

## 离线兜底（默认关闭）

仅当 API 失败且显式传入 `--allow-offline` 时，才用  
`Desktop/面阵对比分析表0531.xlsx` 总表 `品牌=AVT`。

## 字段映射（API）

| API | 统一字段 |
|-----|----------|
| model | model |
| productFamilyName / productSeriesName | product_family / series |
| sensor | sensor（提取 IMX…）+ sensor_raw |
| resolutionH/V/MP | res_w/h, mp |
| pixelSize | pixel_um |
| sensorSize | optical_format（Type 2/3 → `2/3"`） |
| shutter[] | Global / Rolling / … |
| chroma + spectrum | color（含 Mono or Color / SWIR / UV） |
| interface | GigE / USB3 / 10GigE / CXP / CSI-2 / … |
| productSeriesPageLink | url |

## 输出

- `scrapers/storage/clean/avt_cameras.{json,csv,xlsx}`
- `scrapers/storage/clean/avt_sensors.{json,csv}`
- 桌面：`AVT_面阵相机列表.xlsx`
- 原始：`scrapers/storage/raw/avt/cameradata.json`

## 命令

```bash
python -m scrapers.brands.avt.adapter
python -m scrapers.brands.avt.adapter --allow-offline   # API 失败才回退离线
python -m scrapers.brands.avt.adapter --offline-only    # 强制离线（不推荐）
```
