# LUCID Vision Labs (thinklucid.com) — area-scan strategy

## Source
- Official store: https://thinklucid.com/
- Product list: `GET /wp-json/wp/v2/product?per_page=100&page=N&status=publish`
- Detail pages: `/product/{slug}/` with Model SKU tables + Sensor Properties

## Series (industrial)
| Series   | Interface (typical) | SKU prefix examples |
|----------|---------------------|---------------------|
| Atlas    | 5GigE (5GBASE-T)    | ATL… / ATP… (IP67)  |
| Atlas10  | 10GigE              | ATL… / ASX… (SWIR)  |
| Atlas25  | 25GigE (25GBASE-SR) | ATV…                |
| Phoenix  | GigE / USB variants | PHX… / PHXET…       |
| Triton   | GigE                | TRI…                |
| Triton2  | 2.5GigE             | TRT…                |
| Triton10 | 10GigE              | TRX…                |
| Helios   | ToF 3D              | **skip** (not area 2D) |
| Line scan| —                   | **skip** (phase 1 area) |

## Parsing
1. List WP products; keep slugs matching atlas/phoenix/triton (not accessories).
2. For each product page, find tables whose first header cell is `Model SKUs`.
3. Rows → one camera record per SKU (mono/color/polarization × mount/connector variants).
4. Merge Sensor Properties: sensor model, shutter, size, resolution, pixel size, framerate.

## Filters
- Accessories: cable, mount tube, heatsink, lens, NIC, PoE, adapter, card, …
- Helios / ToF: excluded in phase 1 (area-scan 2D).
- No offline 0531 rows for LUCID.

## Run
```bash
python -m scrapers.brands.lucid.adapter
python -m scrapers.brands.lucid.adapter --max-pages 15 --delay 0.2
python -m scrapers.brands.lucid.adapter --from-cache   # reuse raw HTML if present
```

## Outputs
- `scrapers/storage/clean/lucid_cameras.{json,csv,xlsx}`
- Desktop: `LUCID_面阵相机列表.xlsx`
- Sensor index: `lucid_sensors.*` when chips present
