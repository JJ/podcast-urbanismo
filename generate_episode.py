#!/usr/bin/env python3
"""Prepare a podcast episode transcript and artwork prompt from an M4A file."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol


class TranscriptSegment(Protocol):
    start: float
    end: float
    text: str


def episode_title(audio_path: Path) -> str:
    return " ".join(audio_path.stem.replace("_", " ").split())


def transcript_text(segments: Iterable[TranscriptSegment]) -> str:
    return "".join(
        f"[{segment.start:.1f}-{segment.end:.1f}] {segment.text.strip()}\n"
        for segment in segments
    )


def artwork_prompt(title: str) -> str:
    return (
        f"Create a square podcast logo for “{title}”. Match the existing "
        "Podcast Urbanismo series: a circular emblem, deep teal or navy "
        "background, warm sandstone and terracotta architecture, muted olive "
        "details, golden-yellow sun and border, and clean flat geometric "
        "editorial illustration. Depict the episode's central urban-history "
        "ideas with architectural layers and a clear sense of circulation. "
        "Use a balanced 1024x1024 composition with no text, numbers, watermark, "
        "people, photorealism, or 3D rendering. Do not copy a known copyrighted "
        "illustration."
    )


def transcribe(
    audio_path: Path,
    *,
    model_name: str,
    language: str,
    device: str,
    compute_type: str,
) -> tuple[str, float]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise RuntimeError(
            "faster-whisper is required; install it with "
            "'python -m pip install faster-whisper'"
        ) from error

    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    segments, info = model.transcribe(
        str(audio_path),
        language=language,
        beam_size=5,
        vad_filter=True,
    )
    return transcript_text(segments), info.duration


def prepare_episode(
    audio_path: Path,
    episode_number: int,
    *,
    work_dir: Path,
    model_name: str = "small",
    language: str = "es",
    device: str = "cpu",
    compute_type: str = "int8",
) -> tuple[Path, Path]:
    if episode_number < 1:
        raise ValueError("episode number must be positive")
    if audio_path.suffix.lower() != ".m4a":
        raise ValueError("audio input must be an M4A file")
    if not audio_path.is_file():
        raise FileNotFoundError(f"audio input not found: {audio_path}")

    transcript, duration = transcribe(
        audio_path,
        model_name=model_name,
        language=language,
        device=device,
        compute_type=compute_type,
    )
    if not transcript.strip():
        raise RuntimeError("transcription produced no speech")

    episode_dir = work_dir / f"episodio{episode_number}"
    episode_dir.mkdir(parents=True, exist_ok=True)
    transcript_path = episode_dir / "transcripcion.txt"
    prompt_path = episode_dir / "logo-prompt.txt"
    transcript_path.write_text(transcript, encoding="utf-8")
    title = episode_title(audio_path)
    prompt_path.write_text(artwork_prompt(title) + "\n", encoding="utf-8")
    print(
        f"Prepared episode {episode_number}: {title} "
        f"({duration:.1f}s, {len(transcript.splitlines())} segments)"
    )
    return transcript_path, prompt_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe an episode and prepare its artwork prompt."
    )
    parser.add_argument("audio", type=Path, help="M4A audio file")
    parser.add_argument("episode_number", type=int, help="Sequential episode number")
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=Path(".episode-work"),
        help="Directory for generated preparation files (default: .episode-work)",
    )
    parser.add_argument("--model", default="small", help="faster-whisper model")
    parser.add_argument("--language", default="es", help="Audio language")
    parser.add_argument("--device", default="cpu", help="Inference device")
    parser.add_argument("--compute-type", default="int8", help="Compute type")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        transcript_path, prompt_path = prepare_episode(
            args.audio,
            args.episode_number,
            work_dir=args.work_dir,
            model_name=args.model,
            language=args.language,
            device=args.device,
            compute_type=args.compute_type,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as error:
        raise SystemExit(f"Error: {error}") from error
    print(f"Transcript: {transcript_path}")
    print(f"Artwork prompt: {prompt_path}")


if __name__ == "__main__":
    main()
