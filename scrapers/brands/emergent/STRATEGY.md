# Emergent Vision Technologies — area-scan strategy

## Source
- Official: https://emergentvisiontec.com/
- Product list: `https://emergentvisiontec.com/page-sitemap1.xml`
- Leaf product pages under area-scan series (spec tables in HTML)

## Area-scan series (include)
| Series | Prefix | Interface |
|--------|--------|-----------|
| EROS HE | HE- | 10GigE (auto 1–10) |
| HR | HR- | 10GigE |
| HT | HT- | 10GigE |
| BOLT HB | HB- | 25GigE |
| XTREME HX | HX- | 50GigE |
| ZENITH HZ | HZ- | 100GigE |

## Line-scan / TDI（已实现）

| 系列 | 前缀 | 接口 | 系列页 |
|------|------|------|--------|
| PACE | LR / LRT | 10GigE SFP+ | `/products/pace-lr-10gige-cameras-rdma-line-scan/` |
| ACCEL | LB / LBT | 25GigE SFP28 | `/products/accel-lb-25gige-cameras-rdma-line-scan/` |
| PINNACLE | LZ / LZT | 100GigE QSFP28 | `/products/pinnacle-lz-100gige-cameras-rdma-line-scan/` |

解析系列页对比表（Model / Resolution / Line Rate / Sensor / Pixel Size）。

```bash
python -m scrapers.brands.emergent.adapter_linescan
python -m scrapers.brands.emergent.adapter_linescan --from-cache
```

输出：`emergent_linescan_cameras.{json,csv,xlsx}` · 桌面 `Emergent_线阵相机列表.xlsx`

## Parsing
1. Sitemap → product URLs with 3+ path segments under `/products/.../`
2. Detail page first specs table: Sensor, Resolution, Megapixels, Sensor Type, Max Frame Rate, Cell Size, Mount, Shutter, Interface
3. Model from URL slug / H1 (`he-5000-s` → `HE-5000-S`)
4. Color: Sony sensor suffixes LLR=Mono, LQR=Color, MZR/MYR=Polarization; else from page text / multi-sensor expand

## Filters
- No offline 0531 rows
- Skip NICs, software, line-scan, series landing pages without a model leaf

## Run
```bash
python -m scrapers.brands.emergent.adapter
python -m scrapers.brands.emergent.adapter --from-cache
python -m scrapers.brands.emergent.adapter --max-pages 20
```

## Outputs
- `scrapers/storage/clean/emergent_cameras.{json,csv,xlsx}`
- Desktop: `Emergent_面阵相机列表.xlsx`
- Sensor index: `emergent_sensors.*`
