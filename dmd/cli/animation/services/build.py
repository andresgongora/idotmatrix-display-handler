from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageSequence

from dmd.protocol.gif import frames_to_gif, make_playlist_gif
from dmd.protocol.pipeline import encode_gif, encode_png, load_frames, load_image, resize


def resize_media(source: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if source.suffix.lower() in {".gif", ".webp"}:
        frames = resize(load_frames(source))
        output.write_bytes(encode_gif(frames))
        return

    frames = resize(load_image(source))
    output.write_bytes(encode_png(frames))


def build_gif(
    frame_paths: list[Path],
    output: Path,
    *,
    fps: float,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    frames = [Image.open(path) for path in frame_paths]
    try:
        output.write_bytes(frames_to_gif(frames, fps=fps))
    finally:
        for frame in frames:
            frame.close()


def build_playlist(
    clips: list[Path],
    output: Path,
    *,
    fps: float,
    loops_per_clip: int,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    for clip in clips:
        if clip.suffix.lower() != ".gif":
            raise ValueError(f"Playlist clips must be GIF files: {clip}")
    output.write_bytes(
        make_playlist_gif(
            [clip.read_bytes() for clip in clips],
            fps=fps,
            loops_per_clip=loops_per_clip,
        )
    )


def inspect_media(path: Path) -> dict[str, object]:
    image = Image.open(path)
    try:
        frame_count = getattr(image, "n_frames", 1)
        durations = []
        if frame_count > 1:
            for frame in ImageSequence.Iterator(image):
                durations.append(int(frame.info.get("duration", 100) or 100))
        return {
            "path": str(path),
            "format": image.format,
            "width": image.width,
            "height": image.height,
            "mode": image.mode,
            "frames": frame_count,
            "durations_ms": durations,
        }
    finally:
        image.close()
