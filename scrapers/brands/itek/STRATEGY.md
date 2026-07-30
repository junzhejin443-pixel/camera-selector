# 埃科光电（I-TEK）面阵相机策略

## 品牌

- 中文：埃科光电  
- 官网：https://www.i-tek.cn/  
- 面阵入口：`/Product/Camera/AreaScanCameras`  
- 分类 ID：`c_id` 50 / 76 / 157 / 158，`c_pid=26`

## 主数据源（在线）

```
POST https://www.i-tek.cn/list_api_product_camera_area_filter.php
data: page, c_id, c_pid=26, resolution_area, sensor, color, frame_rate, data_interface
```

返回 JSON：`re_data[]`、`total_count`、`count_page`。

每条含：
- `i_id` / `i_title` / `href_url`
- `product_compare_parameter_arr`（列表摘要）
- `basic_parameter_field`（完整规格 JSON 字符串）

**0531 对比表中无此品牌** → 仅官网。

## 字段映射

| 官网 | 统一字段 |
|------|----------|
| 型号 | model |
| 名称 / i_title | product_name |
| 分辨率 | res_w/h |
| 像素大小 | pixel_um |
| 光学尺寸 | optical_format |
| 传感器类型 | shutter + sensor_raw（常无芯片 PN） |
| 图像模式 | color |
| 最大帧率 | fps |
| 数据接口 | interface |
| 镜头接口 | lens_mount |
| href_url | url |

## 命令

```bash
python -m scrapers.brands.itek.adapter
```

## 输出

- `scrapers/storage/clean/itek_cameras.*` / `itek_sensors.*`
- 桌面：`埃科_面阵相机列表.xlsx`

---

## 线阵

| 项 | 值 |
|----|-----|
| API | `POST /list_api_product_camera_filter.php` |
| c_pid | **2** |
| c_id | **25** 全系列（或 49/134/136/180/179 分档） |
| 入口 | `/Product/Camera/LineScanCameras` |

分档：2K(49) · 4K(134) · 8K(136) · 16K(180) · SWIR(179)

规格字段含：**最大行频**、分辨率、像素大小、数据接口、图像模式、镜头接口。

```bash
python -m scrapers.brands.itek.adapter_linescan
python -m scrapers.brands.itek.adapter_linescan --from-cache
```

输出（**不覆盖**面阵）：

- `itek_linescan_cameras.{json,csv,xlsx}`
- 桌面：`埃科_线阵相机列表.xlsx`
