# 海康机器人（Hikrobot）面阵爬数方案

## 入口

| API | 方法 | 用途 |
|-----|------|------|
| `/cn/Api/Foreground/Vision/VisionProductType` | GET | 系列树（工业相机 firstModuleId=27） |
| `/cn/Api/Foreground/Vision/VisionProductContent` | POST | 产品列表 + 表格列 |
| `/cn/Api/Foreground/Vision/VisionProductConfig?id={id}` | GET | 单机规格（镜头、快门、像元等） |

面阵全系列：`secondaryModuleId=259`（工业面阵相机全系列），约 600+ 款。

### 列表 POST body

```json
{
  "firstModuleId": "27",
  "page": 1,
  "secondaryModuleId": "259",
  "size": 50,
  "screening": [],
  "showEol": false
}
```

`VisionConfigDisplay` 列：传感器型号 / 分辨率 / 最大帧率 / 数据接口 / 黑白彩色  
与 `VisionProductConfig[i]`、`VisionProductContent.records[i]` 按页内下标对齐。

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.hikrobot.adapter
python -m scrapers.brands.hikrobot.adapter --max-pages 2 --skip-detail
python -m scrapers.brands.hikrobot.adapter --size 50
```

## 型号颜色规则

`GM/UM/...M` → 黑白；`GC/UC/...C` → 彩色（与官网「黑白/彩色」交叉验证）。

---

## 线阵 / CIS

| secondaryModuleId | 系列 | 说明 |
|-------------------|------|------|
| **45** | CL | 工业线阵相机全系列 |
| **377** | CIS | CIS 微距线阵（需详情补规格） |

列表列（CL）：分辨率 · 像元尺寸 · 数据接口 · 黑白/彩色  
详情关键字段：**最大行频**（kHz）、传感器类型、镜头接口等。

```bash
python -m scrapers.brands.hikrobot.adapter_linescan
python -m scrapers.brands.hikrobot.adapter_linescan --skip-detail
python -m scrapers.brands.hikrobot.adapter_linescan --from-cache
```

输出（**不覆盖**面阵）：

- `hikrobot_linescan_cameras.{json,csv,xlsx}`
- 桌面：`海康_线阵相机列表.xlsx`
