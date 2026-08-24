#!/usr/bin/env bash
set -euo pipefail

output_dir="${1:-dataset/raw/g3p_v1.12}"
archive="G3P_v1.12.zip"
base="https://datapub.gfz-potsdam.de/download/10.5880.G3P.2024.001-CWAniu"

if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required." >&2
  exit 1
fi

mkdir -p "$output_dir"
curl --fail --location --retry 3 --retry-all-errors --continue-at - \
  --output "${output_dir}/${archive}" "${base}/${archive}"
curl --fail --location --retry 3 --retry-all-errors \
  --output "${output_dir}/G3P_v1.12_readme.txt" "${base}/G3P_v1.12_readme.txt"

echo "Saved: ${output_dir}/${archive}"
echo "Validate with: unzip -t '${output_dir}/${archive}'"
