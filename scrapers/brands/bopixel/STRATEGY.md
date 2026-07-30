# 博视像元（BOPIXEL）面阵相机策略

## 品牌

北京博视像元科技 — https://www.bopixel.com/  
英文站：https://en.bopixel.com/  
高端 Fanless 工业/高速相机（CXP、CL、COF 等）。

## 主数据源（在线 API）

站点用 **layui.table** 异步拉 JSON，字段完整，优于解析静态 HTML。

| 用途 | URL |
|------|-----|
| 高速面阵总表 | `GET /product-high-speed.html?page=1&limit=100` |
| 按系列筛选 | 同上 + `relation_id=<系列页 id>` |
| 超高速（少数） | `GET /product-3d.html?relation_id=722&page=1&limit=100` |
| 详情页 | `/product-speed-model/{id}.html` |

请求头建议：`X-Requested-With: XMLHttpRequest`，`Accept: application/json`。

### 面阵字段（high-speed）

| API 字段 | 含义 |
|----------|------|
| title | 型号 |
| resolution | 分辨率 M（兆像素） |
| cmos | 传感器 PN |
| colour | mono / color |
| frame | 帧率 FPS |
| hxv | 像素数 H×V |
| surface | 靶面 |
| um | 像元尺寸 |
| lensInterface | 镜头接口 |
| remarks | 接口/连接器备注 |

### 超高速字段（pub 722）

`title, resolution2, um, exposure, data_interface, input_voltage`

## 排除（面阵 adapter 不做）

- 结构光 3D、线激光轮廓仪、DLP、读码器/智能相机
- 采集卡（BO-CXP12X4 等）

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.bopixel.adapter
python -m scrapers.brands.bopixel.adapter --no-ultrahigh   # 不要超高速 BH 系列
```

## 输出

- `scrapers/storage/clean/bopixel_cameras.{json,csv,xlsx}`
- `bopixel_sensors.*`（有 CMOS PN 时）
- 桌面：`博视像元_面阵相机列表.xlsx`

---

## 线阵 / TDI

| 用途 | URL |
|------|-----|
| 高速线阵/TDI 表 | `GET /product-high-thread.html?page=1&limit=100` |

字段：`title, resolution2, cmos, colour, frame`(行频), `hxv, um, lensInterface, remarks`

系列：BL-GM / BL-GC / BL-TDI（含 9K/8K TDI、SWIR）

```bash
python -m scrapers.brands.bopixel.adapter_linescan
python -m scrapers.brands.bopixel.adapter_linescan --from-cache
```

输出（**不覆盖**面阵）：

- `bopixel_linescan_cameras.{json,csv,xlsx}`
- 桌面：`博视像元_线阵相机列表.xlsx`

## 备注

- 接口多写在 `remarks`（CXP-3/6/12、PoCL、MicroBNC 等）或型号后缀（CL / X1 / X4）
- 0531 对比表无此品牌
