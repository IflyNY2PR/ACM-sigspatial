#!/usr/bin/env bash
set -euo pipefail

output_dir="dataset/raw/wsf3d_v02"
with_material_stock=false

for argument in "$@"; do
  case "$argument" in
    --with-material-stock) with_material_stock=true ;;
    -h|--help)
      echo "Usage: $0 [OUTPUT_DIR] [--with-material-stock]"
      exit 0
      ;;
    *) output_dir="$argument" ;;
  esac
done

if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required." >&2
  exit 1
fi

mkdir -p "$output_dir"
base="https://download.geoservice.dlr.de/WSF3D/files/global"
files=(
  "WSF3D_V02_BuildingArea.tif"
  "WSF3D_V02_BuildingFraction.tif"
  "WSF3D_V02_BuildingHeight.tif"
  "WSF3D_V02_BuildingVolume.tif"
)

for file in "${files[@]}"; do
  echo "Downloading $file"
  curl --fail --location --retry 3 --retry-all-errors --continue-at - \
    --output "${output_dir}/${file}" "${base}/${file}"
done

if [[ "$with_material_stock" == true ]]; then
  stock="WSF3D_V02_MaterialStock_all.tif"
  stock_url="https://download.geoservice.dlr.de/WSF3D_MATSTOCK/files/MaterialStockGlobal/${stock}"
  echo "Downloading $stock"
  curl --fail --location --retry 3 --retry-all-errors --continue-at - \
    --output "${output_dir}/${stock}" "$stock_url"
fi

echo "Saved under: $output_dir"
