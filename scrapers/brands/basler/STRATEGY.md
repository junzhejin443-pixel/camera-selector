# Basler 爬数方案（V1）

## 范围

- **要**：面阵 Area Scan 相机
- **线扫**：见下方「线阵」；3D / ToF / 配件另开
## 数据入口（已验证）

| 层级 | 来源 | 说明 |
|------|------|------|
| 列表/目录 | `GET /api/magento/products` | Magento 目录 API，分页固定 12 条/页 |
| 面阵类目 | `category_id=185` | 实测约 **464** 个型号（2026-07） |
| 商城详情 | `https://www.baslerweb.com/en/shop/{url_key}/` | Nuxt 页内含完整属性（像素、快门等） |
| 文档规格 | `https://docs.baslerweb.com/{model小写}` | **必须小写** slug，如 `aca2440-75um`；含分辨率 H×V、像元、镜头口 |

示例列表请求：

```
https://www.baslerweb.com/api/magento/products?store=emea_en&locale=en&filters={"sort_dir":["asc"],"page":["1"],"category_id":["185"]}
```

`filters` 需 URL encode。`page_size` 参数无效，按 `page=1..N` 翻页。

## 抓取步骤（V1）

1. 分页拉取 `category_id=185` 全部 `items`
2. 解析 `custom_attributesV2` → 统一 schema
3. 从型号名推断 **系列**（acA→ace，a2A→ace 2，boA→boost…）
4. （可选 enrich）请求 `docs.baslerweb.com/{name}` 补：分辨率宽高、像元、镜头口、快门
5. 写出 `storage/clean/basler_cameras.json` + `.csv`
6. 原始 JSON 页缓存到 `storage/raw/basler/`

## 字段映射

| 官网 / 来源 | 统一字段 |
|-------------|----------|
| `name` | `model` |
| 固定 Basler | `brand` |
| 型号前缀规则 | `series` |
| `sensorname` | `sensor` |
| `sensor_resolution_mp` | `mp` |
| `sensor_framerate` | `fps` |
| `interface` | `interface`（再归一） |
| `sensorsize_optical` | `optical_format`（**文本**） |
| `seo_headline` | `remark` / 辅助推断 |
| docs: Resolution (H x V) | `res_w`, `res_h`, `res_text` |
| docs: Pixel Size | `pixel_um` |
| docs: Mono/Color / shutter | `color`, `shutter` |
| docs: Lens Mount | `lens_mount` |
| shop URL | `url` |
| `sku` | `sku`（内部） |

## 系列推断规则（V1）

| 型号前缀 | series |
|----------|--------|
| acA | ace |
| a2A | ace 2 |
| boA | boost |
| daA / dmA | dart |
| puA | pulse |
| meA | med ace |
| 其它 | unknown（待核验） |

## 限速与礼貌

- 列表：约 **2 页/秒** 足够（约 40 页）
- docs enrich：默认 **1 req/s**，可 `--max-enrich N` 限制
- UA 使用常规浏览器标识
- 仅作内部选型库，不公开转售

## 反向：芯片列表

相机拉完后自动（或单独）生成 **以芯片为主键** 的反向表：

```
python -m scrapers.lib.build_chip_index --inputs scrapers/storage/clean/basler_cameras.json
```

产出：

| 文件 | 内容 |
|------|------|
| `basler_sensors.json/csv` | 每个 sensor 一行：厂家猜测、光学尺寸、被多少相机用、机型清单 |
| 字段 `cameras[]` | 反向链接：brand / model / interface / fps / url |

与 `Sensor.xlsx` 的关系：

- **官网反推芯片表**：覆盖「Basler 实际在卖的机型用到的芯」
- **Sensor.xlsx**：手工/历史芯片规格库，可后期 merge（主键 sensor 型号）

厂商猜测规则见 `scrapers/lib/sensor_vendor.py`（IMX→Sony，PYTHON→onsemi，GMAX→Gpixel…）。

## 验收

- 列表条数接近官网面阵数量（约 400+）
- 随机 10 款：`model/sensor/interface/fps/mp` 与官网列表一致
- enrich 样例：`res_w/res_h/pixel_um` 与 docs 表一致
- 芯片表：`unique(sensor)` 与相机上的 sensor 集合一致，且每条有 `camera_count≥1`

## 风险

- `category_id` 若官网改类目会失效 → 配置化，失败时人工更新
- 列表 API **不含** 像元尺寸 / 分辨率像素 → 需 docs 或详情页 enrich
- 部分老型号 docs 可能 404 → `status=list_only`

---

## 线阵

| 项 | 值 |
|----|-----|
| Magento 类目 | **`category_id=194`**（约 27 款） |
| 系列 | **racer** (`raL*`) · **racer 2** (`r2L*`) · **racer 2 TDI** (`r2T*`) |
| 关键属性 | `sensor_resolution_k` · `cameradata_linerate` · `interface` · `sensorname` |
| 像元 | 多从 `seo_headline` 解析（如 `5 µm × 5 µm`） |

```bash
python -m scrapers.brands.basler.adapter_linescan
python -m scrapers.brands.basler.adapter_linescan --from-cache
python -m scrapers.brands.basler.adapter_linescan --max-enrich 10
```

输出（**不覆盖**面阵）：

- `basler_linescan_cameras.{json,csv,xlsx}`
- 桌面：`Basler_线阵相机列表.xlsx`
