# IDS 面阵相机抓取策略

## 现状

- 官网商店 `ids-imaging.com` / store 被 **Cloudflare** 拦截，本机 Playwright 无法稳定过 challenge。
- 1stVision 等二级目录仅有少量型号，覆盖不足。

## Phase 1 数据源（当前实现）

| 来源 | 路径 | 说明 |
|------|------|------|
| 内部对比表 | `Desktop/面阵对比分析表0531.xlsx` → sheet **总表** | `品牌=IDS`，约 654 行 |

**不抓**：促销 / 库存 / 停产标记（表中 IDS 行本身也均为空）。

## 字段映射

| 0531 列 | 统一字段 | 处理 |
|---------|----------|------|
| 型号 | model / series | 从 UI-/U3-/GV-/UV- + 中段字母推系列（SE/CP/LE/FA…） |
| 传感器 | sensor | 原样 + chip_vendor_guess |
| 分辨率 | res_w/h/text | `*` / `x` 解析 |
| 像元大小 | pixel_um | `3.45*3.45um` → 3.45 |
| 光学接口 | optical_format | Excel 分数损坏（0.5→1/2" 等）用 `fix_optical_format` |
| 曝光模式 | shutter | G→Global, R→Rolling |
| 颜色 | color / color_zh | 彩色/黑白 |
| 像素数 | mp | `6.3M` → 6.3（缺则用分辨率估算） |
| 帧率 | fps | 数值 |
| 接口 | interface | U3→USB3, U2→USB2, Gige→GigE |

镜头接口表中无 → `lens_mount=null`。

## 输出

- `scrapers/storage/clean/ids_cameras.{json,csv,xlsx}`
- `scrapers/storage/clean/ids_sensors.{json,csv}`
- 桌面：`IDS_面阵相机列表.xlsx`

## 命令

```bash
python -m scrapers.brands.ids.adapter
python -m scrapers.brands.ids.adapter --xlsx "C:\path\to\面阵对比分析表0531.xlsx"
```

## 后续（可选）

- Cloudflare 可过时：对接 IDS Vision Channel / store API 做增量校验与 URL 回填。
- 1stVision 型号页作二次交叉验证。
