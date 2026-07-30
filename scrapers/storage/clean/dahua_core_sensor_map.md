# 大华/华睿（iRAYPLE）核心编码 → 芯片对照表（校正版）

依据：库内 `dahua_cameras.json` 实测分辨率/像元 + 官方 datasheet / 行业 PN 指纹。
用途：替换错误的「PYTHON1600 / PYTHON3000 / GMAX0505 …」串表。

## 优先核心码

| 核心编码 | 示例型号 | Sensor 芯片 | 芯片厂商 | 分辨率 & 像元 | 画幅/光学 | 快门 | 备注 |
|---|---|---|---|---|---|---|---|
| **3138** | A3138CG000, A3138CG006-300, A3138CU000, A3138MG000 … 共18款 | **SC130GS** | SmartSens | 1.31 MP, 1280×1024, 4.0 µm | 1/2.7" | Global | 官方 A3138 datasheet Sensor=SS, 4.0µm 1/2.7" GS → SC130GS（非 PYTHON1300） |
| **3138** | AB3138MG000 | **IMX426** | Sony | —, — | — | Global | 官方 A3138 datasheet Sensor=SS, 4.0µm 1/2.7" GS → SC130GS（非 PYTHON1300） |
| **3139** | A3139 / AE3139 全系列（含 NOPOE）共10款 | **EV76C560** | Teledyne e2v | 1.31 MP, 1280×1024, 5.3 µm | 1/1.8" | Global | 平台统一 e2v Ruby（原 PYTHON1300/IMX426 已改） |
| **3A29** | AH3A29CG000, AH3A29CU000, AH3A29MG000, AH3A29MU000 | **IMX226** | Sony | 12.39 MP, 4096×3024, 1.998 µm | — | Rolling | 4096×3024@~2.0 ≈ IMX226 12MP；同系 A3A20=IMX226（非 IMX287） |
| **3A20** | A3A20CG8, A3A20MG8, A3A20MU24, AB3A20CU000 … 共10款 | **IMX226** | Sony | 12.00 MP, 4000×3000, 1.85 µm | 1/1.7 | Rolling | 库内已标 IMX226 4000×3000@1.85 |
| **3A20** | AE3A20CG000, AE3A20MG000, AH3A20CG000, AH3A20CU000, AH3A20MG000, AH3A20MU000 | **IMX226** | Sony | 12.22 MP, 4024×3036, 1.85 µm | 1/1.7 | Rolling | 库内已标 IMX226 4000×3000@1.85 |
| **3A20** | AH3A20CU001 | **IMX226** | Sony | —, — | — | Rolling | 库内已标 IMX226 4000×3000@1.85 |
| **5048** | AE5048CG000, AE5048MG000 | **IMX287** | Sony | 0.39 MP, 720×544, 6.9 µm | 1/2.7" | Global | 720×544@6.9 → IMX287 档（非 PYTHON300） |
| **5049** | AH5049CU000, AH5049MU000 | **IMX287** | Sony | 0.39 MP, 720×540, 6.9 µm | — | Global | 720×540@6.9 → IMX287 |
| **5168** | AE5168CG000, AE5168MG000 | **IMX273** | Sony | 1.57 MP, 1440×1088, 3.45 µm | 1/2.7" | Global | 1440×1088@3.45 → IMX273（无 PYTHON1600） |
| **5169** | AH5169CG000, AH5169CU000, AH5169MG000, AH5169MU000 | **IMX273** | Sony | 1.56 MP, 1440×1080, 3.45 µm | — | Global | 1440×1080@3.45 → IMX273 |
| **5208** | AE5208CG000, AE5208MG000 | **SC235** | SmartSens | 1.92 MP, 1600×1200, 3.45 µm | 1/2.7" | Global | 1600×1200@3.45 → SC235（非 PYTHON2000 1920×1200@4.8） |
| **5209** | AH5209CG000, AH5209CU000, AH5209MG000, AH5209MU000 | **IMX430** | Sony | 2.01 MP, 1624×1240, 3.45 µm | — | Global | 1624×1240@3.45 → IMX430（非 IMX249/392） |
| **5308** | AH5308CG000, AH5308MG000 | **IMX265** | Sony | 3.15 MP, 2048×1536, 3.45 µm | 1/2.7" | Global | 2048×1536@3.45 → IMX265（无 PYTHON3000） |
| **5508** | AE5508CG000, AE5508CG010, AE5508MG000, AH5508CG000 … 共7款 | **IMX264** | Sony | 5.01 MP, 2448×2048, 3.45 µm | 1/2.7" | Global | 2448×2048@3.45 → IMX264（PYTHON5000 是 2592×2048@4.8，见 A5501 等） |
| **5508** | AB5508CU102, AB5508CU102-S, AB5508MU102, AB5508MU102-S | **PYTHON5000** | onsemi | —, — | — | Global | 2448×2048@3.45 → IMX264（PYTHON5000 是 2592×2048@4.8，见 A5501 等） |
| **5A09** | AH5A09CG200, AH5A09CU200, AH5A09MG200, AH5A09MU200 | **IMX304** | Sony | 10.08 MP, 4096×2460, 3.45 µm | — | Global | 4096×2460@3.45 → IMX304（非 5MP IMX264） |
| **5E07** | AX5E07CG250, AX5E07MG250, AX5E07MX250 | **GMAX3265** | Gpixel | 46.72 MP, 9344×5000, 3.2 µm | — | Global | 3.2µm 大面阵：7008×7000→GMAX3249；9344×5000/9280×4992→GMAX3265 ROI（非 GMAX0505） |
| **5E07** | AX5E07CT250, AX5E07MT250 | **GMAX3249** | Gpixel | 49.06 MP, 7008×7000, 3.2 µm | — | Global | 3.2µm 大面阵：7008×7000→GMAX3249；9344×5000/9280×4992→GMAX3265 ROI（非 GMAX0505） |
| **5E07** | AX5E07CK250, AX5E07MK250 | **GMAX3265** | Gpixel | 46.33 MP, 9280×4992, 3.2 µm | — | Global | 3.2µm 大面阵：7008×7000→GMAX3249；9344×5000/9280×4992→GMAX3265 ROI（非 GMAX0505） |

## 与错误表对照（勿再采用）

| 核心码 | 错误声称 | 正确（本表） |
|---|---|---|
| 3138 | PYTHON1300 1/2" | **SC130GS 4.0µm 1/2.7"** |
| 3139 | （旧）PYTHON1300 @4.8 / 错标 IMX426 | **EV76C560 (Ruby) @5.3µm 1/1.8"** |
| 3A29 | IMX287 720×540 | **IMX226 4096×3024@~2.0** |
| 5048 | PYTHON300 800×600 | **IMX287 720×544@6.9** |
| 5168 | PYTHON1600 | **IMX273 @3.45** |
| 5208 | PYTHON2000 1920×1200 | **SC235 1600×1200@3.45** |
| 5209 | IMX392/IMX249 | **IMX430 1624×1240@3.45** |
| 5308 | PYTHON3000 | **IMX265 @3.45** |
| 5508 | PYTHON5000 2592×2048 | **IMX264 2448×2048@3.45（PYTHON5000 见 A5501 等）** |
| 5A09 | IMX250/264 5MP | **IMX304 4096×2460@3.45** |
| 5E07 | GMAX0505 25MP@2.5 | **GMAX3265 ROI / GMAX3249 @3.2** |

## 型号明细

### 3138

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| A3138CG000 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| A3138CG006-300 | SC130GS | 1280×1024 | 4.0 | 92.0 | — |
| A3138CU000 | SC130GS | 1280×1024 | 4.0 | 201.0 | USB3 Vision |
| A3138MG000 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| A3138MG006-28 | SC130GS | 1280×1024 | 4.0 | 92.0 | — |
| A3138MG006-300 | SC130GS | 1280×1024 | 4.0 | 92.0 | — |
| A3138MG006-337 | SC130GS | 1280×1024 | 4.0 | 92.0 | — |
| A3138MU000 | SC130GS | 1280×1024 | 4.0 | 201.0 | USB3 Vision |
| AB3138CU000 | SC130GS | 1280×1024 | 4.0 | 201.0 | USB3 Vision |
| AB3138MG000 | IMX426 | None×None | None | None | — |
| AB3138MU000 | SC130GS | 1280×1024 | 4.0 | 201.0 | USB3 Vision |
| AE3138CG000 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AE3138CG010 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AE3138CG010-NOPOE | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AE3138MG000 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AE3138MG010 | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AE3138MG010-NOPOE | SC130GS | 1280×1024 | 4.0 | 92.0 | GigE Vision |
| AH3138CU000 | SC130GS | 1280×1024 | 4.0 | 240.0 | USB3 Vision |
| AH3138MU000 | SC130GS | 1280×1024 | 4.0 | 240.0 | USB3 Vision |

### 3139

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| A3139CG000 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| A3139CU000 | PYTHON1300 | 1280×1024 | 4.8 | 210.0 | USB3 Vision |
| A3139MG000 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| A3139MU000 | PYTHON1300 | 1280×1024 | 4.8 | 201.0 | USB3 Vision |
| AE3139CG000 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| AE3139CG010 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| AE3139CG010-NOPOE | IMX426 | None×None | None | None | — |
| AE3139MG000 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| AE3139MG010 | PYTHON1300 | 1280×1024 | 4.8 | 92.0 | GigE Vision |
| AE3139MG010-NOPOE | IMX426 | None×None | None | None | — |

### 3A29

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH3A29CG000 | IMX226 | 4096×3024 | 1.998 | 9.7 | GigE Vision |
| AH3A29CU000 | IMX226 | 4096×3024 | 1.998 | 31.2 | USB3 Vision |
| AH3A29MG000 | IMX226 | 4096×3024 | 1.998 | 9.7 | GigE Vision |
| AH3A29MU000 | IMX226 | 4096×3024 | 1.998 | 31.2 | USB3 Vision |

### 3A20

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| A3A20CG8 | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| A3A20MG8 | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| A3A20MU24 | IMX226 | 4000×3000 | 1.85 | 30.0 | USB3 Vision |
| AB3A20CU000 | IMX226 | 4000×3000 | 1.85 | 30.0 | USB3 Vision |
| AB3A20MG000 | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| AB3A20MU000 | IMX226 | 4000×3000 | 1.85 | 30.0 | USB3 Vision |
| AE3A20CG000 | IMX226 | 4024×3036 | 1.85 | 9.8 | GigE Vision |
| AE3A20CG010 | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| AE3A20CG010-NOPOE | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| AE3A20MG000 | IMX226 | 4024×3036 | 1.85 | 9.8 | GigE Vision |
| AE3A20MG010 | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| AE3A20MG010-NOPOE | IMX226 | 4000×3000 | 1.85 | 10.0 | GigE Vision |
| AH3A20CG000 | IMX226 | 4024×3036 | 1.85 | 9.7 | GigE Vision |
| AH3A20CU000 | IMX226 | 4024×3036 | 1.85 | 31.7 | USB3 Vision |
| AH3A20CU001 | IMX226 | None×None | None | None | — |
| AH3A20MG000 | IMX226 | 4024×3036 | 1.85 | 9.7 | GigE Vision |
| AH3A20MU000 | IMX226 | 4024×3036 | 1.85 | 31.7 | USB3 Vision |

### 5048

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AE5048CG000 | IMX287 | 720×544 | 6.9 | 308.0 | GigE Vision |
| AE5048MG000 | IMX287 | 720×544 | 6.9 | 308.0 | GigE Vision |

### 5049

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH5049CU000 | IMX287 | 720×540 | 6.9 | 525.0 | USB3 Vision |
| AH5049MU000 | IMX287 | 720×540 | 6.9 | 525.0 | USB3 Vision |

### 5168

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AE5168CG000 | IMX273 | 1440×1088 | 3.45 | 77.0 | GigE Vision |
| AE5168MG000 | IMX273 | 1440×1088 | 3.45 | 77.0 | GigE Vision |

### 5169

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH5169CG000 | IMX273 | 1440×1080 | 3.45 | 78.0 | GigE Vision |
| AH5169CU000 | IMX273 | 1440×1080 | 3.45 | 249.0 | USB3 Vision |
| AH5169MG000 | IMX273 | 1440×1080 | 3.45 | 78.0 | GigE Vision |
| AH5169MU000 | IMX273 | 1440×1080 | 3.45 | 249.0 | USB3 Vision |

### 5208

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AE5208CG000 | SC235 | 1600×1200 | 3.45 | 62.9 | GigE Vision |
| AE5208MG000 | SC235 | 1600×1200 | 3.45 | 62.9 | GigE Vision |

### 5209

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH5209CG000 | IMX430 | 1624×1240 | 3.45 | 60.0 | GigE Vision |
| AH5209CU000 | IMX430 | 1624×1240 | 3.45 | 180.0 | USB3 Vision |
| AH5209MG000 | IMX430 | 1624×1240 | 3.45 | 60.0 | GigE Vision |
| AH5209MU000 | IMX430 | 1624×1240 | 3.45 | 180.0 | USB3 Vision |

### 5308

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH5308CG000 | IMX265 | 2048×1536 | 3.45 | 38.0 | GigE Vision |
| AH5308MG000 | IMX265 | 2048×1536 | 3.45 | 38.0 | GigE Vision |

### 5508

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AB5508CU102 | PYTHON5000 | None×None | None | None | — |
| AB5508CU102-S | PYTHON5000 | None×None | None | None | — |
| AB5508MU102 | PYTHON5000 | None×None | None | None | — |
| AB5508MU102-S | PYTHON5000 | None×None | None | None | — |
| AE5508CG000 | IMX264 | 2448×2048 | 3.45 | 23.0 | GigE Vision |
| AE5508CG010 | IMX264 | 2448×2048 | 3.45 | 24.0 | GigE Vision |
| AE5508MG000 | IMX264 | 2448×2048 | 3.45 | 23.0 | GigE Vision |
| AH5508CG000 | IMX264 | 2448×2048 | 3.45 | 24.0 | GigE Vision |
| AH5508CU000 | IMX264 | 2448×2048 | 3.45 | 75.0 | USB3 Vision |
| AH5508MG000 | IMX264 | 2448×2048 | 3.45 | 24.0 | GigE Vision |
| AH5508MU000 | IMX264 | 2448×2048 | 3.45 | 75.0 | USB3 Vision |

### 5A09

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AH5A09CG200 | IMX304 | 4096×2460 | 3.45 | 11.9 | GigE Vision |
| AH5A09CU200 | IMX304 | 4096×2460 | 3.45 | 38.4 | USB3 Vision |
| AH5A09MG200 | IMX304 | 4096×2460 | 3.45 | 11.9 | GigE Vision |
| AH5A09MU200 | IMX304 | 4096×2460 | 3.45 | 38.4 | USB3 Vision |

### 5E07

| 型号 | sensor | res | pixel_um | fps | interface |
|---|---|---|---|---|---|
| AX5E07CG250 | GMAX3265 | 9344×5000 | 3.2 | 2.6 | GigE Vision |
| AX5E07CK250 | GMAX3265 | 9280×4992 | 3.2 | 17.5 | CL |
| AX5E07CT250 | GMAX3249 | 7008×7000 | 3.2 | 17.4 | 10GigE |
| AX5E07MG250 | GMAX3265 | 9344×5000 | 3.2 | 2.6 | GigE Vision |
| AX5E07MK250 | GMAX3265 | 9280×4992 | 3.2 | 17.5 | CL |
| AX5E07MT250 | GMAX3249 | 7008×7000 | 3.2 | 17.4 | 10GigE |
| AX5E07MX250 | GMAX3265 | 9344×5000 | 3.2 | 44.0 | CXP-6 |

### A9A27（官方 Customized，暂无 PN）

- A9A27MX703: 4096×3072 @2.5 sensor='定制' fps=85.0
- A9A27CX703: 4096×3072 @2.5 sensor='定制' fps=85.0

