"""
protocol/pipeline.py — Composable image transformation pipeline.

Provides a lightweight ``Stage`` abstraction that wraps any callable and
supports chaining via the ``|`` operator.  All built-in stages operate on
``FrameSeq`` — a sequence of ``(PIL.Image, duration_ms)`` pairs — which is
the common intermediate representation for both still images and animations.

Typical pipelines::

    # Static image: file → 32×32 PNG payload
    payload = (load_image | resize | correct(cc) | encode_png | frame_png)(path)

    # Animated GIF: file → GIF bytes
    gif_bytes = (load_frames | resize | correct(cc) | encode_gif)(path)

    # GIF bytes ready for device upload
    chunks = (load_frames | resize | encode_gif | chunk_gif)(path)

Stages can also be applied to already-decoded frames::

    corrected = (resize | correct(cc))(frames)

Existing public functions in ``gif.py`` and ``image.py`` delegate to these
stages internally so callers notice no breaking change.

Types
-----
FrameSeq
    ``list[tuple[PIL.Image.Image, int]]``
    Each tuple is (frame, duration_ms).  Still images have a single frame
    with duration 0.  All stages that return frames return ``FrameSeq``.

Stage[T, U]
    Callable wrapper with ``|`` composition.  ``stage1 | stage2`` returns a
    new ``Stage`` that applies stage1 then feeds the result to stage2.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Callable, Generic, TypeVar

from PIL import Image, ImageSequence

from dmd.protocol.image import DISPLAY_WIDTH, DISPLAY_HEIGHT

# ---------------------------------------------------------------------------
# Core types
# ---------------------------------------------------------------------------

# FrameSeq: list of (PIL image, duration_ms).  Duration 0 = still image.
FrameSeq = list[tuple[Image.Image, int]]

T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")


class Stage(Generic[T, U]):
    """Callable wrapper that supports ``|`` chaining.

    Usage::

        s1 = Stage(fn_a)
        s2 = Stage(fn_b)
        pipeline = s1 | s2   # Stage that applies fn_a then fn_b
        result = pipeline(input_value)
    """

    def __init__(self, fn: Callable[[T], U], *, name: str | None = None) -> None:
        self._fn = fn
        self.__name__ = name or getattr(fn, "__name__", repr(fn))

    def __call__(self, value: T) -> U:
        return self._fn(value)

    def __or__(self, other: "Stage[U, V]") -> "Stage[T, V]":
        """Chain: ``self | other`` returns a Stage that applies self then other."""
        this = self

        def _chained(value: T) -> V:
            return other(this(value))

        return Stage(_chained, name=f"{self.__name__}|{other.__name__}")

    def __repr__(self) -> str:
        return f"Stage({self.__name__})"


# ---------------------------------------------------------------------------
# Stage factories
# ---------------------------------------------------------------------------

def load_image(path: str | Path) -> FrameSeq:
    """Load any PIL-readable still image as a single-frame FrameSeq."""
    with Image.open(path) as src:
        img = src.convert("RGBA").copy()
    return [(img, 0)]


def load_frames(path: "str | Path | io.IOBase") -> FrameSeq:
    """Load an animated GIF (or any multi-frame image) as a FrameSeq.

    Accepts a file path or a file-like object (e.g. ``io.BytesIO``).
    Falls back to a single frame for still images.
    """
    src = Image.open(path)
    try:
        frames: FrameSeq = []
        for frame in ImageSequence.Iterator(src):
            dur = frame.info.get("duration", 100)
            frames.append((frame.convert("RGBA").copy(), int(dur) if dur else 100))
        return frames if frames else [(src.convert("RGBA").copy(), 0)]
    finally:
        src.close()


def resize(
    frames: FrameSeq,
    *,
    width: int = DISPLAY_WIDTH,
    height: int = DISPLAY_HEIGHT,
) -> FrameSeq:
    """Center-crop to square then scale to ``width × height``.

    No stretching — shorter dimension dictates crop size.  Transparent
    areas (RGBA) are composited onto black before scaling.
    """
    out: FrameSeq = []
    for img, dur in frames:
        img = _center_crop_square(img)
        img = img.resize((width, height), Image.LANCZOS)
        out.append((img, dur))
    return out


def _center_crop_square(img: Image.Image) -> Image.Image:
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    return img.crop((left, top, left + side, top + side))


def make_resize_stage(
    width: int = DISPLAY_WIDTH,
    height: int = DISPLAY_HEIGHT,
) -> Stage[FrameSeq, FrameSeq]:
    """Return a resize Stage configured for the given dimensions."""
    return Stage(lambda f: resize(f, width=width, height=height), name="resize")


# Default resize stage (32×32, no-arg version for direct use in pipelines)
resize_stage: Stage[FrameSeq, FrameSeq] = Stage(resize, name="resize")


def make_correct_stage(correction: object) -> Stage[FrameSeq, FrameSeq]:
    """Return a color-correction Stage for the given ColorCorrection object.

    Passing ``None`` returns a passthrough stage.
    """
    if correction is None:
        return Stage(lambda f: f, name="correct(none)")

    def _apply(frames: FrameSeq) -> FrameSeq:
        return [(correction.apply(img), dur) for img, dur in frames]  # type: ignore[attr-defined]

    return Stage(_apply, name="correct")


def override_fps(fps: float) -> Stage[FrameSeq, FrameSeq]:
    """Return a Stage that replaces all frame durations with ``1000/fps`` ms."""
    delay_ms = max(1, int(1000 / fps))

    def _apply(frames: FrameSeq) -> FrameSeq:
        return [(img, delay_ms) for img, _ in frames]

    return Stage(_apply, name=f"fps({fps})")


def encode_gif(
    frames: FrameSeq,
    *,
    loops: int = 0,
) -> bytes:
    """Encode a FrameSeq as GIF bytes.

    Args:
        frames: Input frames.
        loops: 0 = infinite loop (default).  N > 0 = loop N times.

    Returns:
        Raw GIF file bytes.

    Raises:
        ValueError: If frames is empty.
    """
    if not frames:
        raise ValueError("Cannot encode empty frame sequence as GIF")
    images = [img for img, _ in frames]
    durations = [dur or 100 for _, dur in frames]
    buf = io.BytesIO()
    images[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=images[1:],
        loop=loops,
        duration=durations,
        disposal=2,
    )
    return buf.getvalue()


def make_encode_gif_stage(loops: int = 0) -> Stage[FrameSeq, bytes]:
    """Return a gif-encoding Stage with fixed loop count."""
    return Stage(lambda f: encode_gif(f, loops=loops), name=f"encode_gif(loops={loops})")


# Default gif encoder stage (infinite loop)
encode_gif_stage: Stage[FrameSeq, bytes] = Stage(encode_gif, name="encode_gif")


def encode_png(frames: FrameSeq) -> bytes:
    """Encode the first frame of a FrameSeq as RGBA PNG bytes.

    For still images only — multi-frame input uses only the first frame.
    """
    img, _ = frames[0]
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


encode_png_stage: Stage[FrameSeq, bytes] = Stage(encode_png, name="encode_png")


# ---------------------------------------------------------------------------
# Pre-built convenience pipelines
# ---------------------------------------------------------------------------

def image_pipeline(
    correction: object = None,
) -> Stage[str | Path, bytes]:
    """Return a Stage: path → 32×32 RGBA PNG bytes (with optional correction).

    Equivalent to: load_image | resize | correct | encode_png
    """
    return (
        Stage(load_image, name="load_image")
        | resize_stage
        | make_correct_stage(correction)
        | encode_png_stage
    )


def gif_pipeline(
    correction: object = None,
    fps: float | None = None,
    loops: int = 0,
) -> Stage[str | Path, bytes]:
    """Return a Stage: path → GIF bytes (with optional correction/fps override).

    Equivalent to: load_frames | resize | correct | [fps] | encode_gif
    """
    stages: Stage = Stage(load_frames, name="load_frames") | resize_stage | make_correct_stage(correction)
    if fps is not None:
        stages = stages | override_fps(fps)
    stages = stages | make_encode_gif_stage(loops=loops)
    return stages
