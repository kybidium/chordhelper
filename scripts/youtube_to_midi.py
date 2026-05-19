#!/usr/bin/env python3
"""Download audio with yt-dlp and extract MIDI with Basic Pitch."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUTS = ROOT / "outputs"


def slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-._")
    return slug[:80] or "download"


def command_path(name: str) -> str:
    local_bin = Path(sys.executable).with_name(name)
    if local_bin.exists():
        return str(local_bin)

    found = shutil.which(name)
    if found:
        return found

    raise SystemExit(f"Missing required command: {name}")


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    print("+ " + " ".join(command), flush=True)
    return subprocess.run(command, check=True, text=True, capture_output=True)


def download_mp3(url: str, audio_dir: Path) -> Path:
    audio_dir.mkdir(parents=True, exist_ok=True)
    output_template = str(audio_dir / "%(title).120B-%(id)s.%(ext)s")

    result = run(
        [
            command_path("yt-dlp"),
            "--extract-audio",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "0",
            "--restrict-filenames",
            "--no-playlist",
            "--print",
            "after_move:filepath",
            "-o",
            output_template,
            url,
        ]
    )

    candidates = [
        Path(line.strip())
        for line in result.stdout.splitlines()
        if line.strip().lower().endswith(".mp3")
    ]
    existing = [path for path in candidates if path.exists()]

    if not existing:
        existing = sorted(audio_dir.glob("*.mp3"), key=lambda path: path.stat().st_mtime)

    if not existing:
        raise SystemExit("yt-dlp finished, but no MP3 file was found.")

    return existing[-1]


def extract_midi(
    audio_path: Path,
    midi_dir: Path,
    onset_threshold: float = 0.5,
    frame_threshold: float = 0.3,
    minimum_frequency: float | None = None,
    maximum_frequency: float | None = None,
) -> Path:
    midi_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = midi_dir.parent / "tmp"
    cache_dir = midi_dir.parent / "cache"
    temp_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    before = set(midi_dir.glob("*.mid"))
    command = [
        command_path("basic-pitch"),
        "--model-serialization",
        "coreml",
        "--save-midi",
        "--save-note-events",
        "--onset-threshold",
        str(onset_threshold),
        "--frame-threshold",
        str(frame_threshold),
    ]
    if minimum_frequency is not None:
        command.extend(["--minimum-frequency", str(minimum_frequency)])
    if maximum_frequency is not None:
        command.extend(["--maximum-frequency", str(maximum_frequency)])
    command.extend([str(midi_dir), str(audio_path)])

    env = os.environ.copy()
    env["TMPDIR"] = str(temp_dir.resolve())
    env["XDG_CACHE_HOME"] = str(cache_dir.resolve())

    subprocess.run(command, check=True, env=env)

    created = set(midi_dir.glob("*.mid")) - before
    if not created:
        raise SystemExit("Basic Pitch finished, but no MIDI file was created.")

    return max(created, key=lambda path: path.stat().st_mtime)


def url_to_midi(
    url: str,
    run_name: str | None = None,
    outputs_dir: Path = DEFAULT_OUTPUTS,
    onset_threshold: float = 0.5,
    frame_threshold: float = 0.3,
    minimum_frequency: float | None = None,
    maximum_frequency: float | None = None,
) -> Path:
    safe_run_name = slugify(run_name or datetime.now().strftime("run-%Y%m%d-%H%M%S"))
    run_dir = outputs_dir / safe_run_name
    audio_dir = run_dir / "audio"
    midi_dir = run_dir / "midi"

    mp3_path = download_mp3(url, audio_dir)
    print(f"Downloaded MP3: {mp3_path}")

    midi_path = extract_midi(
        mp3_path,
        midi_dir,
        onset_threshold=onset_threshold,
        frame_threshold=frame_threshold,
        minimum_frequency=minimum_frequency,
        maximum_frequency=maximum_frequency,
    )
    print(f"MIDI output: {midi_path}")
    return midi_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download a YouTube URL as MP3, then transcribe it to MIDI with Basic Pitch."
    )
    parser.add_argument("url", help="URL accepted by yt-dlp")
    parser.add_argument(
        "--name",
        help="Output folder name under outputs/. Defaults to a timestamped run folder.",
    )
    parser.add_argument(
        "--outputs-dir",
        type=Path,
        default=DEFAULT_OUTPUTS,
        help="Base output directory. Defaults to ./outputs.",
    )
    parser.add_argument("--onset-threshold", type=float, default=0.5)
    parser.add_argument("--frame-threshold", type=float, default=0.3)
    parser.add_argument("--minimum-frequency", type=float)
    parser.add_argument("--maximum-frequency", type=float)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    url_to_midi(
        args.url,
        run_name=args.name,
        outputs_dir=args.outputs_dir,
        onset_threshold=args.onset_threshold,
        frame_threshold=args.frame_threshold,
        minimum_frequency=args.minimum_frequency,
        maximum_frequency=args.maximum_frequency,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
