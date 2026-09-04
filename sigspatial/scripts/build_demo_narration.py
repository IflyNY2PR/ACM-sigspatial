#!/usr/bin/env python3
"""Create editable English narration audio for the demo kit, never video."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "submission" / "demo-kit"
SCRIPT = KIT / "narration.en.md"
AUDIO = KIT / "audio"
SECTION = re.compile(r"^##\s+(\d+)\s+·\s+(\d{2}:\d{2})–(\d{2}:\d{2})$")


def command_path(name: str) -> str:
    value = shutil.which(name)
    if not value:
        raise RuntimeError(f"Required macOS audio tool is unavailable: {name}")
    return value


def run(command: list[str]) -> str:
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            f"Audio command failed with exit code {completed.returncode}: {completed.stdout}"
        )
    return completed.stdout


def seconds(value: str) -> int:
    minutes, remainder = value.split(":", 1)
    return int(minutes) * 60 + int(remainder)


def parse_script() -> list[dict[str, Any]]:
    lines = SCRIPT.read_text(encoding="utf-8").splitlines()
    scenes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in lines:
        match = SECTION.match(line.strip())
        if match:
            if current:
                current["text"] = " ".join(current.pop("paragraphs")).strip()
                scenes.append(current)
            start, end = match.group(2), match.group(3)
            current = {
                "number": int(match.group(1)),
                "start": start,
                "end": end,
                "slot_seconds": seconds(end) - seconds(start),
                "paragraphs": [],
            }
        elif current and line.strip() and not line.startswith("#"):
            current["paragraphs"].append(line.strip())
    if current:
        current["text"] = " ".join(current.pop("paragraphs")).strip()
        scenes.append(current)
    if len(scenes) != 10 or [item["number"] for item in scenes] != list(range(1, 11)):
        raise RuntimeError("Expected ten numbered narration sections")
    if any(not item["text"] for item in scenes):
        raise RuntimeError("Every narration section must contain spoken text")
    return scenes


def duration(path: Path, afinfo: str) -> float:
    output = run([afinfo, str(path)])
    match = re.search(r"(?:estimated )?duration:\s*([0-9.]+)\s*sec", output)
    if not match:
        raise RuntimeError(f"Could not read audio duration: {path.relative_to(ROOT)}")
    return float(match.group(1))


def synthesize(
    text: str,
    output: Path,
    *,
    say: str,
    afconvert: str,
    voice: str,
    rate: int,
    temporary: Path,
) -> None:
    aiff = temporary / f"{output.stem}.aiff"
    run([say, "-v", voice, "-r", str(rate), "-o", str(aiff), text])
    if aiff.stat().st_size <= 4096:
        raise RuntimeError(
            "macOS speech returned an empty track; run this command with access "
            "to the host speech service"
        )
    converted = temporary / output.name
    run(
        [
            afconvert,
            str(aiff),
            "-o",
            str(converted),
            "-f",
            "WAVE",
            "-d",
            "LEI16@44100",
        ]
    )
    if converted.stat().st_size <= 4096:
        raise RuntimeError(f"Audio conversion returned an empty track: {output.name}")
    output.parent.mkdir(parents=True, exist_ok=True)
    os.replace(converted, output)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compose_timeline(
    scenes: list[dict[str, Any]], output: Path, temporary: Path, total_seconds: int
) -> None:
    sample_rate = 44100
    channels = 1
    sample_width = 2
    audio = bytearray(total_seconds * sample_rate * channels * sample_width)
    for scene in scenes:
        source = AUDIO / f"scene-{scene['number']:02d}.wav"
        with wave.open(str(source), "rb") as track:
            if (
                track.getnchannels(),
                track.getsampwidth(),
                track.getframerate(),
                track.getcomptype(),
            ) != (channels, sample_width, sample_rate, "NONE"):
                raise RuntimeError(f"Unexpected WAV format: {source.relative_to(ROOT)}")
            payload = track.readframes(track.getnframes())
        offset = seconds(scene["start"]) * sample_rate * channels * sample_width
        end = offset + len(payload)
        if end > len(audio):
            raise RuntimeError(f"Scene {scene['number']} extends beyond the timeline")
        audio[offset:end] = payload

    converted = temporary / output.name
    with wave.open(str(converted), "wb") as track:
        track.setnchannels(channels)
        track.setsampwidth(sample_width)
        track.setframerate(sample_rate)
        track.writeframes(audio)
    os.replace(converted, output)


def build(voice: str, rate: int) -> dict[str, Any]:
    say = command_path("say")
    afconvert = command_path("afconvert")
    afinfo = command_path("afinfo")
    scenes = parse_script()
    AUDIO.mkdir(parents=True, exist_ok=True)
    metadata_scenes: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="gridguard-demo-audio-") as directory:
        temporary = Path(directory)
        for scene in scenes:
            output = AUDIO / f"scene-{scene['number']:02d}.wav"
            synthesize(
                scene["text"],
                output,
                say=say,
                afconvert=afconvert,
                voice=voice,
                rate=rate,
                temporary=temporary,
            )
            spoken_seconds = duration(output, afinfo)
            if spoken_seconds < 0.5:
                raise RuntimeError(
                    f"Scene {scene['number']} narration is unexpectedly empty"
                )
            if spoken_seconds > scene["slot_seconds"] - 0.25:
                raise RuntimeError(
                    f"Scene {scene['number']} narration is {spoken_seconds:.2f}s but its "
                    f"slot is only {scene['slot_seconds']}s; increase --rate or shorten text"
                )
            metadata_scenes.append(
                {
                    "scene": scene["number"],
                    "timeline_start": scene["start"],
                    "timeline_end": scene["end"],
                    "slot_seconds": scene["slot_seconds"],
                    "audio_path": str(output.relative_to(KIT)),
                    "audio_duration_seconds": round(spoken_seconds, 3),
                    "available_pause_seconds": round(
                        scene["slot_seconds"] - spoken_seconds, 3
                    ),
                    "sha256": sha256(output),
                }
            )

        full_output = AUDIO / "full-narration.wav"
        full_text = "\n\n".join(scene["text"] for scene in scenes)
        synthesize(
            full_text,
            full_output,
            say=say,
            afconvert=afconvert,
            voice=voice,
            rate=rate,
            temporary=temporary,
        )
        timeline_output = AUDIO / "timeline-narration.wav"
        compose_timeline(scenes, timeline_output, temporary, total_seconds=175)

    metadata = {
        "schema_version": 1,
        "source": str(SCRIPT.relative_to(KIT)),
        "source_sha256": sha256(SCRIPT),
        "voice": voice,
        "language": "en-US",
        "words_per_minute_setting": rate,
        "synthetic_voice": True,
        "target_timeline_seconds": 175,
        "full_narration": {
            "path": str(full_output.relative_to(KIT)),
            "duration_seconds": round(duration(full_output, afinfo), 3),
            "sha256": sha256(full_output),
        },
        "timeline_narration": {
            "path": str(timeline_output.relative_to(KIT)),
            "duration_seconds": round(duration(timeline_output, afinfo), 3),
            "sha256": sha256(timeline_output),
        },
        "scenes": metadata_scenes,
    }
    metadata_path = AUDIO / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="Samantha")
    parser.add_argument("--rate", type=int, default=195)
    args = parser.parse_args()
    if not 120 <= args.rate <= 220:
        parser.error("--rate must be between 120 and 220")
    metadata = build(args.voice, args.rate)
    print(
        f"Built 10 scene tracks, one continuous track, and one "
        f"{metadata['timeline_narration']['duration_seconds']:.3f}s timeline track; "
        f"continuous duration {metadata['full_narration']['duration_seconds']:.3f}s."
    )
    print("Audio only: no video was created or modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
