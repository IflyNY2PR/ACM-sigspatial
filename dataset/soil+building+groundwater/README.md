# Global Input Dataset Catalog

This optional catalog documents three global products considered for natural
background and human-activity indicators. It includes metadata, previews and
download helpers; full source rasters are not included here. These products are
not prerequisites for the bundled GridGuard London demonstration, whose soil
values are declared exercise assumptions.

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

From the repository root, optionally download an AOI as a Cloud Optimized
GeoTIFF (requires GDAL):

```sh
bash "dataset/soil+building+groundwater/download/download-soilgrids-aoi.sh" \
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
bash "dataset/soil+building+groundwater/download/download-wsf3d.sh"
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
bash "dataset/soil+building+groundwater/download/download-g3p.sh"
```

See the [GFZ product record](https://doi.org/10.5880/G3P.2024.001) and the
[GravIS viewer](https://gravis.gfz-potsdam.de/gws) for an interactive preview.
