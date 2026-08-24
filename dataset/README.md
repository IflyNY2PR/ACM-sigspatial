# Global Input Dataset Catalog

This directory documents the three global input products used to construct
natural-background and normal human-activity indicators. It contains previews,
official source links, and reproducible download commands only. Raw data are
excluded from Git because the complete products are large.

## Dataset summary

| Category | Product | Coverage and resolution | Format | License |
|---|---|---|---|---|
| Soil | ISRIC SoilGrids 2.0 | Global land, 250 m; six depths from 0–200 cm | tiled GeoTIFF/VRT | CC BY 4.0 |
| Buildings | DLR World Settlement Footprint 3D v0.2 | Global settlements, about 90 m | GeoTIFF | CC BY 4.0 |
| Groundwater | GFZ Global Gravity-based Groundwater Product v1.12 | Global land excluding Greenland and Antarctica, 0.5°, monthly 2002-04–2023-09 | NetCDF | CC BY 4.0 |

Machine-readable source metadata are in [`metadata/datasets.json`](metadata/datasets.json).

## Soil: SoilGrids

![SoilGrids clay-content preview](previews/soilgrids-clay-yangtze.png)

The preview shows the 0–5 cm mean clay-content layer over the Yangtze Delta.
SoilGrids also provides bulk density, sand, silt, organic carbon, pH, CEC, and
other properties, with mean, quantile, and uncertainty layers. Browse the
[official data catalog](https://files.isric.org/soilgrids/latest/data/) or
[documentation](https://docs.isric.org/globaldata/soilgrids/).

Download an AOI as a Cloud Optimized GeoTIFF (requires GDAL):

```sh
bash dataset/download/download-soilgrids-aoi.sh \
  clay 0-5cm mean 120.08 30.50 121.98 32.71
```

The arguments are `PROPERTY DEPTH STAT XMIN YMIN XMAX YMAX [OUTPUT]`. Downloading
an entire property directory from the catalog can require roughly 120 GB; use
AOI extraction unless a full global mirror is essential. To mirror every depth
and statistic for one property, for example clay, use:

```sh
wget --mirror --no-parent --no-host-directories --cut-dirs=3 \
  --reject 'index.html*' \
  https://files.isric.org/soilgrids/latest/data/clay/
```

## Buildings: WSF3D

![WSF3D building-volume preview](previews/wsf3d-building-volume-yangtze.png)

WSF3D provides global building area, fraction, height, and volume. The preview
shows log-scaled building volume over the Yangtze Delta; the downloaded raster
stores volume in m³. Download all four global layers (about 10.9 GiB):

```sh
bash dataset/download/download-wsf3d.sh
```

Append `--with-material-stock` to also fetch the companion global total-material
stock layer. Individual products can be selected from the
[WSF3D directory](https://download.geoservice.dlr.de/WSF3D/files/global/) and
[material-stock directory](https://download.geoservice.dlr.de/WSF3D_MATSTOCK/files/MaterialStockGlobal/).

## Groundwater: G3P

![G3P groundwater-storage-anomaly preview](previews/g3p-gwsa-global-2020-12.png)

G3P contains monthly groundwater storage anomalies and uncertainty in
millimetres equivalent water height. Download the official v1.12 archive
(about 1.2 GiB):

```sh
bash dataset/download/download-g3p.sh
```

See the [GFZ product record](https://doi.org/10.5880/G3P.2024.001) and the
[GravIS viewer](https://gravis.gfz-potsdam.de/gws) for an interactive preview.

## Interpretation limits

- SoilGrids describes the upper 2 m and is not a deep-delta consolidation model.
- WSF3D estimates aggregated building stock, not foundations, code compliance,
  live load, or contact pressure.
- G3P is a 0.5° storage-anomaly product filtered at 200 km; it is not local head,
  pumping, recharge, or permitted-withdrawal data.

The first two previews use project AOI subsets. The groundwater preview uses the
December 2020 layer from the locally validated G3P v1.11 archive; downloads are
pinned to the newer v1.12 release. Preview colors are for visual inspection and
must not be interpreted as classification thresholds.
