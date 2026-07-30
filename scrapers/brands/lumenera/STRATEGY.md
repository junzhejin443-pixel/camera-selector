# Teledyne Lumenera — area-scan strategy

## Note on name
User often writes **LUMENERE** → correct brand **Lumenera** (now Teledyne Vision Solutions / Teledyne Lumenera).

## Source
- Official: https://www.teledynevisionsolutions.com/
- LT Series USB3: `/products/lt-series-usb3/` (product table)
- LT Series Board Level: `/products/lt-series-board-level/`

## Phase 1 scope
- Area-scan industrial LT series only
- Include: **In Production**, **NRND**
- Skip: **Discontinued** catalog rows (legacy Lt225/345/… etc.)
- No offline 0531 rows for Lumenera

## Fields from product table
Product · MP · FPS · Pixel Size · Spectrum · Sensor · Status

## Interface
- USB3 series → USB3
- Board level (…B) → USB3 board-level (still USB3)

## Run
```bash
python -m scrapers.brands.lumenera.adapter
python -m scrapers.brands.lumenera.adapter --include-discontinued
```

## Outputs
- `scrapers/storage/clean/lumenera_cameras.{json,csv,xlsx}`
- Desktop: `Lumenera_面阵相机列表.xlsx`
