#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 PROPERTY DEPTH STAT XMIN YMIN XMAX YMAX [OUTPUT.tif]" >&2
  echo "Example: $0 clay 0-5cm mean 120.08 30.50 121.98 32.71" >&2
}

if [[ $# -lt 7 || $# -gt 8 ]]; then
  usage
  exit 2
fi

property="$1"
depth="$2"
stat="$3"
xmin="$4"
ymin="$5"
xmax="$6"
ymax="$7"
output="${8:-dataset/raw/soilgrids/${property}_${depth}_${stat}.tif}"

if ! command -v gdal_translate >/dev/null 2>&1; then
  echo "gdal_translate is required. Install GDAL before running this script." >&2
  exit 1
fi

if [[ ! "$property" =~ ^[a-z0-9]+$ ]]; then
  echo "Invalid property slug: $property" >&2
  exit 2
fi

case "$depth" in
  0-5cm|5-15cm|15-30cm|30-60cm|60-100cm|100-200cm) ;;
  *) echo "Unsupported depth: $depth" >&2; exit 2 ;;
esac

case "$stat" in
  mean|Q0.05|Q0.5|Q0.95|uncertainty) ;;
  *) echo "Unsupported statistic: $stat" >&2; exit 2 ;;
esac

mkdir -p "$(dirname "$output")"
base="https://files.isric.org/soilgrids/latest/data"
url="${base}/${property}/${property}_${depth}_${stat}.vrt"

echo "Source: $url"
gdal_translate \
  -projwin "$xmin" "$ymax" "$xmax" "$ymin" \
  -projwin_srs EPSG:4326 \
  -of COG \
  -co COMPRESS=DEFLATE \
  -co BIGTIFF=IF_SAFER \
  "/vsicurl/${url}" \
  "$output"

echo "Saved: $output"
