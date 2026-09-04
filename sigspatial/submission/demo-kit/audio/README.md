# Narration audio

This directory contains editable English narration audio generated from
`../narration.en.md` with the macOS `Samantha` synthetic voice at a rate setting
of 195.

- `scene-01.wav` through `scene-10.wav` align to the ten storyboard slots.
- `timeline-narration.wav` is the recommended edit track; its silence places each
  scene at the scripted start time and makes the file exactly 2:55.
- `full-narration.wav` is a continuous, lossless reference read without scene gaps.
- `metadata.json` records the voice, rate, source hash, durations, available
  pause within each slot, and audio hashes.

The scene tracks are recommended for editing because they can be moved without
changing the rest of the narration. A human recording can replace them without
changing the script or subtitles. Synthetic narration should be disclosed if
used in the submitted video.

Regenerate audio only with:

```bash
python3 scripts/build_demo_narration.py
```

This command creates audio only and never invokes a video encoder.
