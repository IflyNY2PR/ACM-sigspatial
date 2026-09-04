#!/usr/bin/env python3
"""Build and verify the narrated GridGuard demo video on macOS."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ASSET_SCRIPT = ROOT / "scripts" / "render_demo_assets.py"
ENCODER_SOURCE = ROOT / "scripts" / "encode_demo_video.m"
DEFAULT_WORK_DIR = ROOT / "outputs" / "demo-video"
DEFAULT_OUTPUT = ROOT / "submission" / "gridguard-demo.mp4"
DEFAULT_SUBTITLES = ROOT / "submission" / "gridguard-demo.en.srt"
DEFAULT_METADATA = ROOT / "submission" / "gridguard-demo.metadata.json"

WIDTH = 1920
HEIGHT = 1080
FPS = 30
MAX_DURATION_SECONDS = 180.0
BUILD_LIMIT_SECONDS = 178.0
AUDIO_OFFSET_SECONDS = 0.35
TAIL_PADDING_SECONDS = 0.85


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(command: list[str], *, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.returncode:
        quoted = " ".join(command)
        raise RuntimeError(f"Command failed ({result.returncode}): {quoted}\n{result.stdout}")
    return result.stdout


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Required macOS tool is unavailable: {name}")
    return path


def audio_duration(path: Path, afinfo: str) -> float:
    output = run([afinfo, str(path)])
    match = re.search(r"estimated duration:\s*([0-9.]+)\s*sec", output)
    if not match:
        match = re.search(r"duration:\s*([0-9.]+)\s*sec", output)
    if not match:
        raise RuntimeError(f"Could not read narration duration from {path}\n{output}")
    value = float(match.group(1))
    if value <= 0 or path.stat().st_size < 1024:
        raise RuntimeError(
            f"Speech synthesis produced an invalid file: {path} "
            f"({path.stat().st_size} bytes, {value:.3f} s). On managed macOS "
            "this command may need permission to use the system speech service."
        )
    return value


def timecode(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"


def write_subtitles(scenes: list[dict[str, Any]], path: Path) -> None:
    cues: list[str] = []
    cursor = 0.0
    for number, scene in enumerate(scenes, start=1):
        start = cursor + float(scene["audioOffset"])
        end = min(
            cursor + float(scene["duration"]) - 0.12,
            start + float(scene["audioDuration"]),
        )
        wrapped = "\n".join(
            textwrap.wrap(
                scene["narration"],
                width=72,
                break_long_words=False,
                break_on_hyphens=False,
            )
        )
        cues.append(f"{number}\n{timecode(start)} --> {timecode(end)}\n{wrapped}")
        cursor += float(scene["duration"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(cues) + "\n", encoding="utf-8")


def build_plan(
    storyboard: dict[str, Any],
    work_dir: Path,
    say: str,
    afinfo: str,
    voice: str,
    rate: int,
) -> dict[str, Any]:
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    scenes: list[dict[str, Any]] = []
    cursor = 0.0
    for source in storyboard["scenes"]:
        image = Path(source["image"]).resolve()
        narration_file = Path(source["narration_file"]).resolve()
        audio = (audio_dir / f"{source['id']}.aiff").resolve()
        if not image.is_file() or not narration_file.is_file():
            raise RuntimeError(f"Missing rendered scene input for {source['id']}")
        if audio.exists():
            audio.unlink()
        run(
            [
                say,
                "-v",
                voice,
                "-r",
                str(rate),
                "-f",
                str(narration_file),
                "-o",
                str(audio),
            ]
        )
        spoken = audio_duration(audio, afinfo)
        duration = math.ceil(
            (AUDIO_OFFSET_SECONDS + spoken + TAIL_PADDING_SECONDS) * FPS
        ) / FPS
        scenes.append(
            {
                "id": source["id"],
                "title": source["title"],
                "narration": source["narration"],
                "image": str(image),
                "audio": str(audio),
                "audioDuration": round(spoken, 6),
                "audioOffset": AUDIO_OFFSET_SECONDS,
                "start": round(cursor, 6),
                "duration": round(duration, 6),
            }
        )
        cursor += duration
    if cursor > BUILD_LIMIT_SECONDS:
        raise RuntimeError(
            f"Narrated storyboard is {cursor:.3f} seconds. It must be at most "
            f"{BUILD_LIMIT_SECONDS:.0f} seconds to retain a safety margin below the "
            f"{MAX_DURATION_SECONDS:.0f}-second submission limit."
        )
    return {
        "schemaVersion": 1,
        "width": WIDTH,
        "height": HEIGHT,
        "fps": FPS,
        "voice": voice,
        "speechRateWordsPerMinute": rate,
        "maximumDurationSeconds": MAX_DURATION_SECONDS,
        "buildLimitSeconds": BUILD_LIMIT_SECONDS,
        "durationSeconds": round(cursor, 6),
        "scenes": scenes,
    }


def compile_encoder(work_dir: Path, clang: str) -> Path:
    executable = work_dir / "encode-demo-video"
    module_cache = work_dir / "clang-module-cache"
    module_cache.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["CLANG_MODULE_CACHE_PATH"] = str(module_cache)
    output = run(
        [
            clang,
            "-fobjc-arc",
            "-fmodules",
            "-framework",
            "Foundation",
            "-framework",
            "AVFoundation",
            "-framework",
            "CoreMedia",
            "-framework",
            "CoreVideo",
            "-framework",
            "CoreGraphics",
            "-framework",
            "ImageIO",
            str(ENCODER_SOURCE),
            "-o",
            str(executable),
        ],
        env=env,
    )
    if output.strip():
        print(output.rstrip())
    return executable


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--subtitles", type=Path, default=DEFAULT_SUBTITLES)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--voice", default="Samantha")
    parser.add_argument("--rate", type=int, default=180)
    args = parser.parse_args()

    if not 100 <= args.rate <= 240:
        raise RuntimeError("Speech rate must be between 100 and 240 words per minute")
    work_dir = args.work_dir.resolve()
    output = args.output.resolve()
    subtitles = args.subtitles.resolve()
    metadata_path = args.metadata.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)

    python = require_tool("python3")
    say = require_tool("say")
    afinfo = require_tool("afinfo")
    clang = require_tool("clang")

    print("Rendering data-driven demo scenes...")
    print(run([python, str(ASSET_SCRIPT), "--output-dir", str(work_dir)]).rstrip())
    storyboard_path = work_dir / "storyboard.json"
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))

    print(f"Synthesizing {len(storyboard['scenes'])} narration tracks...")
    plan = build_plan(storyboard, work_dir, say, afinfo, args.voice, args.rate)
    plan_path = work_dir / "video-plan.json"
    plan_path.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_subtitles(plan["scenes"], subtitles)

    print("Encoding 1920x1080 H.264 video and narration...")
    encoder = compile_encoder(work_dir, clang)
    silent = work_dir / "gridguard-demo.silent.mp4"
    encoder_output = run([str(encoder), str(plan_path), str(silent), str(output)])
    print(encoder_output.rstrip())
    duration_match = re.search(r"and\s+([0-9.]+)\s+s final MP4", encoder_output)
    if not duration_match:
        raise RuntimeError("Encoder did not report the final MP4 duration")
    if "Verified output: 1920x1080 at 30.000 fps with 1 audio track(s)" not in encoder_output:
        raise RuntimeError("Encoder did not verify the expected video and audio tracks")
    final_duration = float(duration_match.group(1))
    if final_duration > MAX_DURATION_SECONDS:
        raise RuntimeError(
            f"Final video duration {final_duration:.3f} exceeds the "
            f"{MAX_DURATION_SECONDS:.0f}-second limit"
        )
    if output.stat().st_size < 100_000:
        raise RuntimeError(f"Encoded MP4 is unexpectedly small: {output.stat().st_size} bytes")

    preview = output.with_suffix(".preview.png")
    if not preview.is_file():
        raise RuntimeError("Encoder did not create the preview frame")
    source_inputs = [
        ROOT / "outputs" / "lfb-136884-17082024" / "summary.json",
        ROOT / "outputs" / "lfb-136884-17082024" / "agent-plan.json",
        ROOT / "outputs" / "lfb-136884-17082024" / "analysis.gpkg",
        ROOT / "data" / "external" / "osm" / "manifest.json",
        ROOT / "app" / "agent_runtime.py",
        ROOT / "app" / "server.py",
        ROOT / "app" / "static" / "index.html",
        ROOT / "app" / "static" / "styles.css",
        ROOT / "app" / "static" / "app.js",
        ROOT / "scripts" / "render_demo_assets.py",
        ROOT / "scripts" / "build_demo_video.py",
        ROOT / "scripts" / "encode_demo_video.m",
        ROOT / "submission" / "system-architecture.svg",
        ROOT / "workflow.png",
    ]
    metadata = {
        "schema_version": 1,
        "title": "GridGuard — auditable GeoAI for urban fire exposure screening",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "capture_mode": (
            "Data-driven rendered product demonstration generated from submitted "
            "artifacts; not a browser recording."
        ),
        "video": {
            "path": str(output.relative_to(ROOT)),
            "container": "MP4",
            "video_codec": "H.264",
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "duration_seconds": final_duration,
            "maximum_allowed_seconds": MAX_DURATION_SECONDS,
            "bytes": output.stat().st_size,
            "sha256": sha256_file(output),
        },
        "narration": {
            "language": "en",
            "voice": args.voice,
            "rate_words_per_minute": args.rate,
            "synthetic_voice": True,
        },
        "subtitles": {
            "path": str(subtitles.relative_to(ROOT)),
            "format": "SubRip",
            "sha256": sha256_file(subtitles),
        },
        "preview": {
            "path": str(preview.relative_to(ROOT)),
            "sha256": sha256_file(preview),
        },
        "source_inputs": [
            {
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256_file(path),
            }
            for path in source_inputs
        ],
        "scenes": [
            {
                "id": scene["id"],
                "title": scene["title"],
                "narration": scene["narration"],
                "image": str(Path(scene["image"]).relative_to(ROOT)),
                "audio_duration_seconds": scene["audioDuration"],
                "audio_offset_seconds": scene["audioOffset"],
                "start_seconds": scene["start"],
                "duration_seconds": scene["duration"],
            }
            for scene in plan["scenes"]
        ],
    }
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Built {output.relative_to(ROOT)}: {final_duration:.3f} s, "
        f"{output.stat().st_size:,} bytes, sha256 {metadata['video']['sha256']}"
    )
    print(f"Subtitles: {subtitles.relative_to(ROOT)}")
    print(f"Metadata: {metadata_path.relative_to(ROOT)}")
    print(f"Preview: {preview.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
