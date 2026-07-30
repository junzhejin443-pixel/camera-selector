# SVS-Vistek — area-scan strategy

## Context
- Brand: SVS-Vistek (now under **Allied Vision** product family)
- Legacy site `svs-vistek.com` redirects to alliedvision.com
- AV product pages for exo/fxo/hr/shr are JS-heavy; leaf specs exist but list/API incomplete from static HTML

## Phase 1 source
- **Primary:** Desktop `面阵对比分析表0531.xlsx` brand=`SVS` (~163 rows, full specs)
- **Optional:** Allied Vision detail pages when URL known (e.g. `/en/products/area-scan-cameras/shr/view/...`)

## Series (from model prefix)
| Prefix | Series | Typical interface |
|--------|--------|-------------------|
| exo | exo | GigE / USB3 / CL |
| fxo | fxo | 10/25/100GigE / CXP |
| hr | HR | 10/100GigE / CL / CXP |
| shr | SHR | 10GigE / CXP |
| eco | eco | legacy compact |

## Color
- Model letter: `M` mono, `C` color (e.g. hr387MXGE / hr387CXGE)
- Offline 颜色 column as fallback

## Run
```bash
python -m scrapers.brands.svs.adapter
python -m scrapers.brands.svs.adapter --xlsx "C:\path\to\面阵对比分析表0531.xlsx"
```

## Outputs
- `scrapers/storage/clean/svs_cameras.{json,csv,xlsx}`
- Desktop: `SVS_面阵相机列表.xlsx`
- Sensors: `svs_sensors.*`
