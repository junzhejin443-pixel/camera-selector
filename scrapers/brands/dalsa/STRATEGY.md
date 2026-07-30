# Teledyne DALSA 相机策略

## 1) 面阵 Area Scan

| 来源 | URL |
|------|-----|
| Model Finder | `.../modelselector/?f4872=Area%20Scan` |

产品线：Genie Nano / Falcon4-CLHS / LT Series  
排除：Blackfly / Oryx / Linea / Piranha / 科研 PIXIS 等。

```bash
python -m scrapers.brands.dalsa.adapter
```

输出：`dalsa_cameras.*` · 桌面 `DALSA_面阵相机列表.xlsx`

---

## 2) 线阵 Line Scan / TDI / CIS

| 来源 | URL |
|------|-----|
| Model Finder | `.../modelselector/?f4872=Line%20Scan` |

表头：Product · H. Resolution · Line Rate · Pixel Size · Interface · Spectrum

保留产品线：

| 系列 | 说明 |
|------|------|
| Linea / Linea Lite / Linea2 / Linea ML | CMOS 线阵 |
| Linea HS / Linea HS2 | 高速 / TDI 向 |
| Linea SWIR | SWIR 线阵 |
| Piranha4 | 多线 / TDI 经典线 |
| AxCIS | Contact Image Sensor |
| Tetra / Kaleido / OctoPlus | 其它 DALSA 线阵族 |

排除：Pylon IR 等非 DALSA 工业线阵；面阵机型。

```bash
python -m scrapers.brands.dalsa.adapter_linescan
python -m scrapers.brands.dalsa.adapter_linescan --from-cache
```

输出（**不覆盖**面阵文件）：

- `dalsa_linescan_cameras.{json,csv,xlsx}`
- 桌面：`DALSA_线阵相机列表.xlsx`

字段差异：`res_w`=水平分辨率，`line_rate_khz`/`line_rate_text`=行频，`category=线阵`，`scan_type=line-scan`。