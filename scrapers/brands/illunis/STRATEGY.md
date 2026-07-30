# illunis 面阵相机策略

## 官网限制

`illunis.com` 对本机 IP 返回 **403 Forbidden**（非 Cloudflare 挑战页，静态 403）。
因此 **不能直接抓官网**，改为多源在线镜像 + 离线表补全。

## 数据源（优先在线）

| 优先级 | 来源 | 用途 |
|--------|------|------|
| 1 | [STEMMER IMAGING USA](https://www.stemmer-imagingusa.com/cameras/illunis/area-scan) | CMV-50/71/120 SKU 矩阵、接口/帧率 |
| 2 | [EXPO21XX illunis](https://www.expo21xx.com/industrial-vision/20178_st3_board-camera/default.htm) | 官网产品文案镜像：传感器/分辨率/快门 |
| 3 | [EPIX illunis Bundle](https://www.epixinc.com/products/system_illunis.htm) | EMC 分辨率（51/65/103/250） |
| 4 | 官网产品页公开摘要 / Wayback 产品列表 | 产品族清单（EMC2-152、EMC-128 等） |
| 5 | 桌面 `面阵对比分析表0531.xlsx` | TEC 等离线行补全（`--include-offline`） |

## 产品族（面阵）

- **CMV**：CMV-50 / 71 / 120 / 250（经典外壳，CL / USB3 / GigE）
- **EMC / EMC2**：轻量嵌入式 51 / 65 / 103 / 128 / 152 / 250，CL 或 10GigE
- 排除：CLC 镜头控制器（非相机）

## 命令

```bash
python -m scrapers.brands.illunis.adapter
python -m scrapers.brands.illunis.adapter --include-offline
```

## 输出

- `illunis_cameras.*` / `illunis_sensors.*`
- 桌面：`illunis_面阵相机列表.xlsx`
