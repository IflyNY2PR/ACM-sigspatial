# Society data: NPP-VIIRS-like nighttime lights V2

This optional research background directory contains the **2020** and **2021** global annual NPP-VIIRS-like nighttime-light products, Version 2. The original ZIP archives are retained with Git LFS tracking. They are not required to run the bundled GridGuard London case.

![Global nighttime-light preview for 2020 and 2021](previews/nppviirs-like-v2-2020-2021.png)

## Retained files

| Year | Archive | ZIP size | Contained GeoTIFF size | CRS |
| --- | --- | ---: | ---: | --- |
| 2020 | `raw/nppviirs_like_V2_2020.zip` | 82,415,922 bytes | 10,113,341,314 bytes | EPSG:4326 |
| 2021 | `raw/nppviirs_like_V2_2021.zip` | 85,697,228 bytes | 10,115,810,602 bytes | EPSG:4326 |

Both GeoTIFFs are single-band `float32` global rasters with dimensions 80,149 × 31,392 pixels, covering approximately 180°W–180°E and 65°S–76°N. GDAL or Rasterio can read them through a ZIP virtual filesystem without fully extracting the rasters.

## Source and attribution

The contributors are Bailang Yu and Zuoqi Chen. The provider is the **National Earth System Science Data Center**, <https://www.geodata.cn>. The full catalog covers 1992–2025. Dataset DOI: [10.12009/YRDR.2026.3001.ver1.db](https://doi.org/10.12009/YRDR.2026.3001.ver1.db).

The associated methodology paper is [The 1992–2024 Global NPP-VIIRS-like Nighttime Light Annual Data from Deep Learning Super-Resolution Reconstruction](https://doi.org/10.34133/remotesensing.0874).

The provider's data-use statement requires source attribution and citation. The retained metadata do not identify a standard open-source data license; consult the provider's terms for any additional redistribution or commercial use.

## Product method

The source description uses a super-resolution Attention U-Net with skip connections and attention-gated residual features to harmonize DMSP-OLS and NPP-VIIRS observations. Landsat-derived EVI contributes to the EANTLI input. A relationship trained on the 2013 EANTLI and NPP-VIIRS annual product is applied to earlier years; the later sequence is built from NPP-VIIRS monthly products.

The documented input families are annual Landsat EVI, harmonized DMSP-OLS nighttime lights, NPP-VIIRS monthly nighttime lights, the Global Daily Water Body Dataset, Version 1 nighttime lights, simulated NPP-VIIRS nighttime lights, and radiance-calibrated DMSP-OLS nighttime lights.

## Spatial reference

| Property | Value |
| --- | --- |
| CRS | WGS 84 / EPSG:4326 |
| Nominal resolution | 500 m (15 arcsec) |
| Retained file pixel size | Approximately 0.0044916° |
| Units | nW·cm⁻²·sr⁻¹ |
| Type | Single-band `float32` |
| NoData | `-3.4028235e+38` |

## Validation reported by the source

The source description compares the 2012 product with NPP-VIIRS annual data at 100,000 random pixels, 34,000 cities and 3,000 provincial regions, including saturated DMSP-OLS areas.

| Scale | R² | RMSE |
| --- | ---: | ---: |
| Pixels | 0.66 | 2.01 |
| City total nighttime lights | 0.91 | 4,311 |
| Provincial total nighttime lights | 0.93 | 39,225 |
| Saturated DMSP-OLS areas | 0.54 | 20 |

These are source-reported product validation statistics, not GridGuard evaluation results.

## Archive integrity

| File | SHA-256 |
| --- | --- |
| `nppviirs_like_V2_2020.zip` | `2443968d95956ca3d97765a78e03aa065fbd47ed1cfd63102b7a5ae159230212` |
| `nppviirs_like_V2_2021.zip` | `02db58660c323237f2796275cebba8f62bf04387e0d882519847971961b63a0b` |

## Preview generation

The preview is downsampled directly from each archived GeoTIFF without extracting the full source raster. Both years use the same `log1p` display transform and color scale. The visualization does not modify the source files.

See [machine-readable metadata](metadata/datasets.json) and the [preview generator](scripts/generate_preview.py).
