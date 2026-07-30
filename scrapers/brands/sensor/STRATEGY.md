# 芯片库（Sensor）方案

## 数据来源

| 来源 | 路径 | 作用 |
|------|------|------|
| 手工库 | `Desktop/Sensor.xlsx`（项目内 `data/Sensor.xlsx`） | 规格主数据：分辨率/像元/光学尺寸/曝光/颜色 |
| 相机反推 | `*_sensors.json`（如 basler_sensors） | 补充「哪些相机在用」；xlsx 没有的芯也会补进来 |

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.lib.import_sensor_xlsx
python -m scrapers.lib.import_sensor_xlsx --no-merge-cameras   # 只要 xlsx
```

## 产出

```
scrapers/storage/clean/sensor_library.json
scrapers/storage/clean/sensor_library.csv
```

## 字段

| 字段 | 说明 |
|------|------|
| sensor | 芯片型号 |
| chip_vendor | 来自 Excel sheet 的厂商 |
| res_w/h, pixel_um, optical_format | 规格（光学尺寸强制文本） |
| shutter / color | Global/Rolling；Mono/Color/Both |
| camera_count / camera_models | 反向关联相机（merge 后） |
| status | from_xlsx / xlsx+cameras / cameras_only |

## 清洗点

- Excel 把 `1/3` 变成小数或日期 → `fix_optical_format`
- 曝光 `G/R` → Global/Rolling
- 颜色 `ALL` → Both
- Sheet `Cannon` → Canon
