# Baumer 面阵相机策略

## 官网状态（2026-07）

| 路径 | 结果 |
|------|------|
| `baumer.com` / `baumer.cn` / `media.baumer.com` | **Cloudflare** 拦截（requests 403 / challenge） |
| Playwright headless | 首页偶发可开；**产品列表/详情持续 Attention Required** |
| 公开 JSON API | 未找到可用端点 |

因此 **Phase 1 主源 = 离线对比表**（与 IDS 同因）。  
待 CF 放宽或你方提供浏览器导出 HTML/Excel 后，可改为官网优先。

## Phase 1 数据源

| 来源 | 路径 |
|------|------|
| 内部对比表 | `Desktop/面阵对比分析表0531.xlsx` → sheet **总表** → `品牌=Baumer` |

约 **242** 行，无促销/停产标记；型号无重复。

## 系列前缀（表内）

VCXG / VCXU / VLG / LXG / VLXT / LXC / VEXG / MXG / HXG …

## 字段

同 IDS 离线映射：分辨率 `*`、像元、光学分数修复、G/R、U3/Gige/2Gige/CL/10G…

## 输出

- `scrapers/storage/clean/baumer_cameras.{json,csv,xlsx}`
- `scrapers/storage/clean/baumer_sensors.{json,csv}`
- 桌面：`Baumer_面阵相机列表.xlsx`

## 命令

```bash
python -m scrapers.brands.baumer.adapter
```

---

## 线阵（结论：无独立产品线 · 不产出 `*_linescan_*`）

**调查日期：2026-07-19**

| 问题 | 结论 |
|------|------|
| 是否有独立工业线扫/TDI 系列？ | **否**（无类似 Basler racer / DALSA Linea / JAI Sweep 的专用线阵 SKU 族） |
| 官网工业相机入口 | 仅 CX / LX / EX / QX 等 **面阵** CMOS 系列 |
| TDS 中的 “LineScan” | CX/LX 等 **面阵** 的 **Partial Scan / 行窗 ROI 模式**（多行高度可配），**不是** 1 行线阵传感器 |
| SmartApplets | 有 **Line Scan Emulation**（矩阵传感器仿真线扫），属软件功能 |
| 代理商表述 | Movetec 等明确写：*Several of Baumer's CX and LX series cameras can also be used as line scan cameras*（可当线扫用，本身仍是面阵） |

### 决策

- **不创建** `baumer_linescan_cameras.*` / `adapter_linescan.py`
- 避免把面阵 Partial Scan 型号伪造成线阵，污染选型库 `scan_type=line-scan`
- 若业务需要「能当线扫用的 Baumer 面阵」，请在选型侧用面阵表 + 备注「支持 LineScan 模式 / Partial Scan」，勿入线阵文件

### 参考链接（CF 下可能需浏览器）

- CX: baumer.com …/cx-series  
- LX / VLXT: baumer.com …/lxseries  
- SmartApplets Line Scan Emulation 新闻页  
- 代理说明: movetec.fi/en/product/line-scan-cameras/（Baumer 段）
