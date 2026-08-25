# ACM SIGSPATIAL data workspace

用于整理 ACM SIGSPATIAL 项目的全球环境与社会活动数据、来源元数据、按需下载脚本和可复现预览图。

## 数据目录

| 主题 | 数据 | 时间范围 | 本仓库存储方式 |
|---|---|---|---|
| Natural background | SoilGrids 2.0、WSF3D v0.2、G3P v1.12 | 静态产品；地下水为 2002-04 至 2023-09 | 元数据和按需下载脚本 |
| Society data | NPP-VIIRS-like NTL Data Version 2 | 当前包含 2020、2021 年年度产品 | Git LFS 压缩包、元数据和预览图 |

详细说明：

- [`dataset/soil+building+groundwater`](dataset/soil+building+groundwater/README.md)
- [`dataset/society-data`](dataset/society-data/README.md)

> 大型数据文件由 Git LFS 管理。普通浏览和稀疏检出不会自动解压 GeoTIFF。

DDL: 2026-09-04
