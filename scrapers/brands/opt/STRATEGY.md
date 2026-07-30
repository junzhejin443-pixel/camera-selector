# OPT 奥普特 — camera strategy

## Source
- Official: https://www.optmv.com/
- Camera hub: `/product/camera.html`
- Encrypted list API: `POST /Ajax/AjaxHandler_OPT.ashx`
  - cmd=`xxglq_xjxx_searchlist`
  - Params TDES-encrypted via site `Ajax/TDES.js` (Node)

---

## Area-scan (phase 1)

### Series (area-scan, include)
| Series ID | Name | Notes |
|-----------|------|-------|
| 788 | CC1 | GigE / USB3 通用面阵 |
| 307 | CH1 | 高分辨率 / 10GigE / CL / CXP |
| 379481 | CM1 | 多光谱 / SWIR InGaAs 等 |

### Exclude from area adapter
- CL1 (253591) 线阵 — see linescan adapter

### Fields from list table
系列 · 型号 · 芯片(CMOS/InGaAs) · 分辨率 · 芯片尺寸 · 帧率 · 数据接口 · url

### Color heuristic
- Model segment `-M` → Mono, `-C` → Color, `-S` → often SWIR mono

### Run
```bash
python -m scrapers.brands.opt.adapter
python -m scrapers.brands.opt.adapter --from-cache
```

### Outputs
- `scrapers/storage/clean/opt_cameras.{json,csv,xlsx}`
- Desktop: `OPT_面阵相机列表.xlsx`

---

## Line-scan / CL1 (phase 2)

### Series
| Series ID | Name | Notes |
|-----------|------|-------|
| **253591** | **CL1** | 工业线阵，2K–16K；GigE / Camera Link / 10GigE / CXP |

Series page: https://www.optmv.com/content/details294_253591.html  
English hub: https://en.optmv.com/content/details256_51124.html (Series L1)

### List API
Same as area-scan with `id=(253591)` only.

Raw cache files:
- `scrapers/storage/raw/opt/list_cl1_page_*.html`
- Fallback seed: `list_cl1_page_curated.html` (public specs when shell/API blocked)

### Fields mapping (list → linescan schema)
| List column | Schema field |
|-------------|--------------|
| 系列 | product_name; series fixed `CL1` |
| 型号 | model (`OPT-CL1-…`) |
| 芯片 | sensor_raw (usually CMOS) |
| 分辨率 | res_w / res_h / res_text (pure line → h=1) |
| 芯片尺寸 | optical_format (if present) |
| 行频 / 帧率（fps）* | line_rate_khz / line_rate_text (*CL1 list often reuses fps cell for kHz) |
| 数据接口 | interface (GigE / CL / 10GigE / CXP) |
| link | url |

### Model naming
`OPT-CL1-{M|C}{2|4|8|16}-{G3|L3|L|XG3}-…`
- **M** = Mono, **C** = Color  
- **G3** ≈ GigE, **L3/L** ≈ Camera Link, **XG3** ≈ 10GigE  
- Multi-row color (e.g. `4096×3`, `8320×12`) kept as-is; `scan_type=line-scan` (not TDI unless labelled)

### Category band
2K / 4K / 8K / 16K from res_w or model token.

### Fallback
If TDES/Node/API fails: curated public models from optmv.com / optmv.net / distributor pages  
(e.g. OPT-CL1-M2-G3-01, M4-G3-03, C4-G3-03, M4-L3-04, M8-L3-01, C8-L3-01, C8-L-01, M16-L-01, M4-XG3-03, M8-XG3-02, C4-XG3-01, M16-XG3-05, …).

### Run
```bash
python -m scrapers.brands.opt.adapter_linescan
python -m scrapers.brands.opt.adapter_linescan --from-cache
python -m scrapers.brands.opt.adapter_linescan --curated-only
python scrapers/brands/opt/_write_linescan_xlsx_stdlib.py   # rebuild xlsx from JSON only
```

### Outputs (do **not** overwrite `opt_cameras.*`)
- `scrapers/storage/clean/opt_linescan_cameras.{json,csv,xlsx}`
- Desktop: `OPT_线阵相机列表.xlsx`
