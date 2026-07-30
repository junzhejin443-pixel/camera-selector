# The Imaging Source (TIS) — area-scan strategy

## Source
- Official: https://www.theimagingsource.com/
- Industrial / Board / Unique series pages with product tables
- Locale: `en-us` preferred

## Series (examples)
| Series | Form | Interface (typical) |
|--------|------|---------------------|
| 33U / 37U / 38U / 32U / 27U / 2U | industrial | USB3 |
| 33G / 38G | industrial | GigE |
| 47G | board | GigE |
| board 27u/32u/37u/… | board | USB3 / GigE by series |
| Visus / Visus-IP67 | industrial | GigE |
| 33U/33G Polarsens | unique | USB3 / GigE |
| 42 MP AFU | industrial | USB (single product) |

## Model prefixes
| Prefix | Color |
|--------|-------|
| DMK / DMM / ViM | Mono |
| DFK / DFM / ViC | Color |
| Polarsens SKUs | Polarization |

## Parsing
1. Landing pages: industrial / board / unique → series URLs
2. Each series HTML table: Product Code, MP, Resolution, FPS, Format, Sensor, Shutter, Pixel Size
3. Color from SKU prefix (table Mono/Color often icon-only / empty)
4. Interface from series letter (U→USB3, G→GigE) + page text

## Filters
- Phase 1: current catalog series tables only (no discontinued support dump)
- No offline 0531 rows for this brand
- Accessories / optics / software skipped (not on camera series tables)

## Run
```bash
python -m scrapers.brands.imagingsource.adapter
python -m scrapers.brands.imagingsource.adapter --from-cache
```

## Outputs
- `scrapers/storage/clean/imagingsource_cameras.{json,csv,xlsx}`
- Desktop: `ImagingSource_面阵相机列表.xlsx`
- Sensor index: `imagingsource_sensors.*`
