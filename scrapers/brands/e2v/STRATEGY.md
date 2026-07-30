# Teledyne e2v 线阵相机策略

## 品牌

Teledyne **e2v** 工业线阵相机（现挂 Teledyne Vision Solutions）：

| 系列 | 说明 |
|------|------|
| **UNiiQA+** | 低成本 2K/4K/16K 线阵（CL / NBASE-T） |
| **ELiiXA+** | 高速多线 CMOS（2K–16K，CXP/CL/NBASE-T） |
| **OctoPlus** | 2K 高速（CL/USB3，Model Finder 仍在产） |

注：官方将 UNiiQA+/ELiiXA+ 标为 **Legacy**；Elite 为 **传感器** 非整机，本 adapter 不抓。

## 数据源

1. **ELiiXA+** 在线表：`/products/eliixa-plus/`（Playwright）  
   列：Product · Resolution · Spectrum · Interface · Pixel · Max Line Rate · Status
2. **UNiiQA+** 在线表常失效 → **Wayback** 快照表（2025-02）  
   `web.archive.org/.../products/uniiqa-plus/`
3. **Model Finder** Line Scan：`?f4872=Line%20Scan` → 过滤 OctoPlus / EV71*

## 命令

```bash
cd C:\Users\22082\camera-selector
python -m scrapers.brands.e2v.adapter_linescan
python -m scrapers.brands.e2v.adapter_linescan --from-cache
```

## 输出

- `scrapers/storage/clean/e2v_linescan_cameras.{json,csv,xlsx}`
- 桌面：`E2V_线阵相机列表.xlsx`
