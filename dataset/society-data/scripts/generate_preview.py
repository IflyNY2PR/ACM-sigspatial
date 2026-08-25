"""Generate a comparable preview without extracting the 10 GB GeoTIFFs.

The GeoTIFFs are uncompressed tiled BigTIFF files stored inside deflated ZIP
archives. Their tile index is located at the end of each member. This script
first reads that index, then reopens the member and scans its contiguous tiles
once from beginning to end. It therefore avoids the repeated decompression
caused by random window reads through a ZIP virtual filesystem.
"""

from __future__ import annotations

import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
OUTPUT = ROOT / "previews" / "nppviirs-like-v2-2020-2021.png"
YEARS = (2020, 2021)
SUBDIVISIONS = 2  # 128 px TIFF tile -> four 64 x 64 preview cells


mpl.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "sans-serif"],
        "font.size": 8,
        "axes.linewidth": 0.7,
    }
)


@dataclass(frozen=True)
class Layout:
    width: int
    height: int
    tile_width: int
    tile_height: int
    tile_offset: int
    tile_bytes: int
    tile_count: int
    bounds: tuple[float, float, float, float]


def _read_doubles(stream, offset: int, count: int) -> tuple[float, ...]:
    stream.seek(offset)
    return struct.unpack(f"<{count}d", stream.read(count * 8))


def read_layout(archive: Path, member: str) -> Layout:
    with zipfile.ZipFile(archive) as bundle, bundle.open(member) as stream:
        header = stream.read(16)
        if header[:2] != b"II" or struct.unpack("<H", header[2:4])[0] != 43:
            raise ValueError(f"{member} is not a little-endian BigTIFF")

        ifd_offset = struct.unpack("<Q", header[8:16])[0]
        stream.seek(ifd_offset)
        entry_count = struct.unpack("<Q", stream.read(8))[0]
        tags: dict[int, tuple[int, int, int]] = {}
        for _ in range(entry_count):
            tag, value_type, count, value = struct.unpack("<HHQQ", stream.read(20))
            tags[tag] = (value_type, count, value)

        width = tags[256][2]
        height = tags[257][2]
        tile_width = tags[322][2]
        tile_height = tags[323][2]
        tile_count = tags[324][1]

        byte_count_offset = tags[325][2]
        stream.seek(byte_count_offset)
        byte_counts = np.frombuffer(stream.read(tile_count * 8), dtype="<u8")
        if not np.all(byte_counts == byte_counts[0]):
            raise ValueError("Variable TIFF tile byte counts are not supported")

        tile_offset_array = tags[324][2]
        stream.seek(tile_offset_array)
        tile_offsets = np.frombuffer(stream.read(tile_count * 8), dtype="<u8")
        tile_bytes = int(byte_counts[0])
        if not np.all(np.diff(tile_offsets) == tile_bytes):
            raise ValueError("TIFF tiles are not contiguous and row-major")

        scale = _read_doubles(stream, tags[33550][2], tags[33550][1])
        tiepoint = _read_doubles(stream, tags[33922][2], tags[33922][1])
        left = tiepoint[3] - tiepoint[0] * scale[0]
        top = tiepoint[4] + tiepoint[1] * scale[1]
        right = left + width * scale[0]
        bottom = top - height * scale[1]

    return Layout(
        width=width,
        height=height,
        tile_width=tile_width,
        tile_height=tile_height,
        tile_offset=int(tile_offsets[0]),
        tile_bytes=tile_bytes,
        tile_count=tile_count,
        bounds=(left, right, bottom, top),
    )


def read_preview(year: int) -> tuple[np.ndarray, Layout]:
    archive = RAW / f"nppviirs_like_V2_{year}.zip"
    member = f"nppviirs_like_V2_{year}.tif"
    layout = read_layout(archive, member)

    tile_columns = (layout.width + layout.tile_width - 1) // layout.tile_width
    tile_rows = (layout.height + layout.tile_height - 1) // layout.tile_height
    if tile_columns * tile_rows != layout.tile_count:
        raise ValueError("Unexpected TIFF tile grid")
    if layout.tile_width != 128 or layout.tile_height != 128 or layout.tile_bytes != 65536:
        raise ValueError("Unexpected TIFF tile shape or data type")

    output = np.full(
        (tile_rows * SUBDIVISIONS, tile_columns * SUBDIVISIONS), np.nan, dtype=np.float32
    )
    bytes_per_tile_row = tile_columns * layout.tile_bytes

    with zipfile.ZipFile(archive) as bundle, bundle.open(member) as stream:
        stream.seek(layout.tile_offset)
        for tile_row in range(tile_rows):
            raw = stream.read(bytes_per_tile_row)
            if len(raw) != bytes_per_tile_row:
                raise EOFError(f"Incomplete tile row {tile_row} in {member}")
            values = np.frombuffer(raw, dtype="<f4").reshape(
                tile_columns,
                SUBDIVISIONS,
                layout.tile_height // SUBDIVISIONS,
                SUBDIVISIONS,
                layout.tile_width // SUBDIVISIONS,
            )
            valid = np.where((values >= 0) & np.isfinite(values), np.log1p(values), np.nan)
            reduced = np.nanmean(valid, axis=(2, 4))
            output[
                tile_row * SUBDIVISIONS : (tile_row + 1) * SUBDIVISIONS
            ] = reduced.transpose(1, 0, 2).reshape(SUBDIVISIONS, -1)
            if (tile_row + 1) % 25 == 0 or tile_row + 1 == tile_rows:
                print(f"{year}: {tile_row + 1}/{tile_rows} tile rows", flush=True)

    output_height = (layout.height + 63) // 64
    output_width = (layout.width + 63) // 64
    return output[:output_height, :output_width], layout


def main() -> None:
    arrays: dict[int, np.ndarray] = {}
    layouts: dict[int, Layout] = {}
    for year in YEARS:
        arrays[year], layouts[year] = read_preview(year)

    if not np.allclose(layouts[2020].bounds, layouts[2021].bounds):
        raise ValueError("Input rasters do not share geographic bounds")
    valid = np.concatenate([array[np.isfinite(array) & (array > 0)] for array in arrays.values()])
    vmax = float(np.percentile(valid, 99.7))
    bounds = layouts[2020].bounds

    figure, axes = plt.subplots(2, 1, figsize=(11.8, 6.3), constrained_layout=True)
    image = None
    for label, axis, year in zip(("a", "b"), axes, YEARS, strict=True):
        image = axis.imshow(
            arrays[year],
            extent=bounds,
            origin="upper",
            cmap="inferno",
            vmin=0,
            vmax=vmax,
            interpolation="nearest",
            rasterized=True,
        )
        axis.set_facecolor("#07070a")
        axis.set_xlim(-180, 180)
        axis.set_ylim(-65, 76)
        axis.set_xticks([-120, -60, 0, 60, 120])
        axis.set_yticks([-60, -30, 0, 30, 60])
        axis.grid(color="white", alpha=0.12, linewidth=0.4)
        axis.tick_params(colors="#444444", length=2)
        axis.set_title(str(year), loc="left", fontsize=11, fontweight="bold", pad=5)
        axis.text(-0.045, 1.02, label, transform=axis.transAxes, fontsize=10, fontweight="bold")

    figure.suptitle("NPP–VIIRS-like Nighttime Lights V2", fontsize=15, fontweight="bold")
    colorbar = figure.colorbar(image, ax=axes, orientation="horizontal", fraction=0.035, pad=0.04)
    colorbar.set_label("Mean log1p nighttime-light intensity (shared scale)")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUTPUT, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
