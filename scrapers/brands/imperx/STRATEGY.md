# Imperx 面阵相机策略

## 主数据源（在线）

| 来源 | URL |
|------|-----|
| Camera Selector API | `GET https://phplaravel-1490141-5681968.cloudwaysapps.com/api/camera2s` |
| CCD 补充表 | `https://www.imperx.com/ccd-cameras/` HTML 表 |

页面入口：https://imperx.com/camera-selector/

API 字段：model, type, megapixel, resolution, sensor_name, optical_size, fps, spectrum, interfaces, hyperlink, tec/ip67/swir。

当前 API 以 **CMOS Cheetah** 为主（~134，已含 M/C 拆分）。**Bobcat CCD** 从官网 CCD 列表页补入。

## 离线

0531 有 Imperx 172 行；**默认不用**。

## 命令

```bash
python -m scrapers.brands.imperx.adapter
```

## 输出

- `imperx_cameras.*` / `imperx_sensors.*`
- 桌面：`Imperx_面阵相机列表.xlsx`
