"""
Unit tests for protocol/pipeline.py — no hardware, no BLE.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image

from dmd.protocol.pipeline import (
    Stage,
    FrameSeq,
    load_image,
    load_frames,
    resize,
    make_correct_stage,
    override_fps,
    encode_gif,
    encode_png,
    make_encode_gif_stage,
    image_pipeline,
    gif_pipeline,
    resize_stage,
    encode_gif_stage,
    encode_png_stage,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _solid(w: int, h: int, color: tuple = (200, 100, 50, 255)) -> Image.Image:
    img = Image.new("RGBA", (w, h), color)
    return img


def _make_frames(n: int, size: tuple = (64, 64)) -> FrameSeq:
    return [(_solid(*size, color=(i * 20, 0, 0, 255)), 100) for i in range(n)]


def _make_gif_bytes(n: int = 3, size: tuple = (32, 32)) -> bytes:
    frames = [_solid(*size, color=(i * 40, 0, 0, 255)) for i in range(n)]
    buf = io.BytesIO()
    frames[0].save(
        buf, format="GIF", save_all=True, append_images=frames[1:],
        loop=0, duration=[100] * n, disposal=2,
    )
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Stage chaining
# ---------------------------------------------------------------------------

class TestStage:
    def test_call(self) -> None:
        s = Stage(lambda x: x + 1)
        assert s(5) == 6

    def test_pipe_two(self) -> None:
        s = Stage(lambda x: x + 1) | Stage(lambda x: x * 2)
        assert s(3) == 8  # (3+1)*2

    def test_pipe_three(self) -> None:
        s = Stage(lambda x: x + 1) | Stage(lambda x: x * 2) | Stage(lambda x: x - 1)
        assert s(3) == 7  # ((3+1)*2)-1

    def test_repr(self) -> None:
        s = Stage(lambda x: x, name="myfn")
        assert "myfn" in repr(s)

    def test_chained_name(self) -> None:
        s = Stage(lambda x: x, name="a") | Stage(lambda x: x, name="b")
        assert "a" in s.__name__ and "b" in s.__name__


# ---------------------------------------------------------------------------
# load_image
# ---------------------------------------------------------------------------

class TestLoadImage:
    def test_returns_single_frame(self, tmp_path) -> None:
        img = _solid(64, 64)
        p = tmp_path / "img.png"
        img.save(p)
        frames = load_image(p)
        assert len(frames) == 1

    def test_frame_is_rgba(self, tmp_path) -> None:
        img = Image.new("RGB", (32, 32), (100, 200, 50))
        p = tmp_path / "img.png"
        img.save(p)
        frames = load_image(p)
        assert frames[0][0].mode == "RGBA"

    def test_duration_zero(self, tmp_path) -> None:
        img = _solid(32, 32)
        p = tmp_path / "img.png"
        img.save(p)
        frames = load_image(p)
        assert frames[0][1] == 0


# ---------------------------------------------------------------------------
# load_frames
# ---------------------------------------------------------------------------

class TestLoadFrames:
    def test_gif_returns_multiple_frames(self, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(_make_gif_bytes(5))
        frames = load_frames(p)
        assert len(frames) == 5

    def test_still_returns_one_frame(self, tmp_path) -> None:
        img = _solid(64, 64)
        p = tmp_path / "still.png"
        img.save(p)
        frames = load_frames(p)
        assert len(frames) == 1

    def test_accepts_bytesio(self) -> None:
        buf = io.BytesIO(_make_gif_bytes(3))
        frames = load_frames(buf)
        assert len(frames) == 3

    def test_durations_positive(self, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(_make_gif_bytes(3))
        frames = load_frames(p)
        assert all(dur > 0 for _, dur in frames)


# ---------------------------------------------------------------------------
# resize
# ---------------------------------------------------------------------------

class TestResize:
    def test_output_size(self) -> None:
        frames = _make_frames(2, size=(128, 128))
        out = resize(frames)
        assert all(img.size == (32, 32) for img, _ in out)

    def test_center_crop_wide(self) -> None:
        # Wide image 64×32: should crop to 32×32 centered
        frames = [(_solid(64, 32), 0)]
        out = resize(frames)
        assert out[0][0].size == (32, 32)

    def test_center_crop_tall(self) -> None:
        # Tall image 32×64: should crop to 32×32 centered
        frames = [(_solid(32, 64), 0)]
        out = resize(frames)
        assert out[0][0].size == (32, 32)

    def test_preserves_durations(self) -> None:
        frames = [(_solid(64, 64), 200), (_solid(64, 64), 300)]
        out = resize(frames)
        assert [dur for _, dur in out] == [200, 300]

    def test_custom_dimensions(self) -> None:
        frames = _make_frames(1, size=(100, 100))
        out = resize(frames, width=16, height=16)
        assert out[0][0].size == (16, 16)

    def test_already_32x32_unchanged_size(self) -> None:
        frames = _make_frames(1, size=(32, 32))
        out = resize(frames)
        assert out[0][0].size == (32, 32)


# ---------------------------------------------------------------------------
# make_correct_stage
# ---------------------------------------------------------------------------

class TestCorrectStage:
    def test_none_is_passthrough(self) -> None:
        frames = _make_frames(2)
        stage = make_correct_stage(None)
        out = stage(frames)
        assert len(out) == 2
        assert out[0][0] is frames[0][0]  # same object, no copy

    def test_calls_correction_apply(self) -> None:
        called = []

        class FakeCorrection:
            def apply(self, img):
                called.append(True)
                return img

        frames = _make_frames(3)
        stage = make_correct_stage(FakeCorrection())
        out = stage(frames)
        assert len(called) == 3
        assert len(out) == 3


# ---------------------------------------------------------------------------
# override_fps
# ---------------------------------------------------------------------------

class TestOverrideFps:
    def test_sets_uniform_duration(self) -> None:
        frames = [(_solid(32, 32), 200), (_solid(32, 32), 50)]
        out = override_fps(10.0)(frames)
        assert all(dur == 100 for _, dur in out)

    def test_duration_formula(self) -> None:
        frames = _make_frames(1)
        out = override_fps(20.0)(frames)
        assert out[0][1] == 50  # 1000/20 = 50ms


# ---------------------------------------------------------------------------
# encode_gif
# ---------------------------------------------------------------------------

class TestEncodeGif:
    def test_gif_magic_bytes(self) -> None:
        frames = _make_frames(2, size=(32, 32))
        gif = encode_gif(frames)
        assert gif[:6] == b"GIF89a"

    def test_loops_zero_by_default(self) -> None:
        # GIF with loop=0 should have Netscape extension with 0 iterations
        frames = _make_frames(2, size=(32, 32))
        gif = encode_gif(frames)
        assert b"NETSCAPE" in gif  # Netscape loop extension present

    def test_encode_gif_stage_equivalent(self) -> None:
        frames = _make_frames(2, size=(32, 32))
        assert encode_gif(frames) == encode_gif_stage(frames)

    def test_multi_frame(self) -> None:
        frames = _make_frames(5, size=(32, 32))
        gif = encode_gif(frames)
        decoded = Image.open(io.BytesIO(gif))
        assert decoded.n_frames == 5


# ---------------------------------------------------------------------------
# encode_png
# ---------------------------------------------------------------------------

class TestEncodePng:
    def test_png_magic(self) -> None:
        frames = _make_frames(1, size=(32, 32))
        png = encode_png(frames)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    def test_uses_first_frame_only(self) -> None:
        frames = _make_frames(3, size=(32, 32))
        png = encode_png(frames)
        decoded = Image.open(io.BytesIO(png))
        assert decoded.size == (32, 32)

    def test_encode_png_stage_equivalent(self) -> None:
        frames = _make_frames(1, size=(32, 32))
        assert encode_png(frames) == encode_png_stage(frames)


# ---------------------------------------------------------------------------
# Pre-built pipelines
# ---------------------------------------------------------------------------

class TestImagePipeline:
    def test_path_to_png(self, tmp_path) -> None:
        img = _solid(64, 64)
        img.save(tmp_path / "src.png")
        pipe = image_pipeline()
        png = pipe(tmp_path / "src.png")
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        decoded = Image.open(io.BytesIO(png))
        assert decoded.size == (32, 32)

    def test_with_correction(self, tmp_path) -> None:
        img = _solid(64, 64)
        img.save(tmp_path / "src.png")

        applied = []

        class FakeCC:
            def apply(self, i):
                applied.append(True)
                return i

        pipe = image_pipeline(correction=FakeCC())
        pipe(tmp_path / "src.png")
        assert applied  # correction was invoked


class TestGifPipeline:
    def test_path_to_gif(self, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(_make_gif_bytes(4, size=(64, 64)))
        pipe = gif_pipeline()
        gif = pipe(p)
        assert gif[:6] == b"GIF89a"
        decoded = Image.open(io.BytesIO(gif))
        assert decoded.size == (32, 32)

    def test_fps_override(self, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(_make_gif_bytes(3, size=(32, 32)))
        pipe = gif_pipeline(fps=5.0)
        gif = pipe(p)
        decoded = Image.open(io.BytesIO(gif))
        decoded.seek(0)
        # Duration should be ~200ms (1000/5)
        assert decoded.info.get("duration", 0) == 200


# ---------------------------------------------------------------------------
# Stage composition with pipeline stages
# ---------------------------------------------------------------------------

class TestPipelineComposition:
    def test_resize_then_encode_png(self, tmp_path) -> None:
        img = _solid(200, 100)
        img.save(tmp_path / "wide.png")
        pipeline = (
            Stage(load_image, name="load")
            | resize_stage
            | encode_png_stage
        )
        png = pipeline(tmp_path / "wide.png")
        decoded = Image.open(io.BytesIO(png))
        assert decoded.size == (32, 32)

    def test_resize_then_encode_gif(self, tmp_path) -> None:
        p = tmp_path / "big.gif"
        p.write_bytes(_make_gif_bytes(2, size=(100, 80)))
        pipeline = (
            Stage(load_frames, name="load")
            | resize_stage
            | encode_gif_stage
        )
        gif = pipeline(p)
        assert gif[:6] == b"GIF89a"


# ---------------------------------------------------------------------------
# Extended pipeline tests
# ---------------------------------------------------------------------------

class TestMakeResizeStage:
    def test_custom_dimensions(self) -> None:
        from dmd.protocol.pipeline import make_resize_stage
        stage = make_resize_stage(16, 16)
        frames = _make_frames(1, size=(64, 64))
        out = stage(frames)
        assert out[0][0].size == (16, 16)

    def test_default_32x32(self) -> None:
        from dmd.protocol.pipeline import make_resize_stage
        stage = make_resize_stage()
        frames = _make_frames(1, size=(64, 64))
        out = stage(frames)
        assert out[0][0].size == (32, 32)


class TestMakeEncodeGifStage:
    def test_with_loops(self) -> None:
        from dmd.protocol.pipeline import make_encode_gif_stage
        stage = make_encode_gif_stage(loops=5)
        frames = _make_frames(2, size=(32, 32))
        gif = stage(frames)
        assert gif[:6] == b"GIF89a"
        assert b"NETSCAPE" in gif

    def test_default_infinite_loops(self) -> None:
        from dmd.protocol.pipeline import make_encode_gif_stage
        stage = make_encode_gif_stage()
        frames = _make_frames(2, size=(32, 32))
        gif = stage(frames)
        assert b"NETSCAPE" in gif


class TestEncodeGifLoops:
    def test_loops_nonzero(self) -> None:
        frames = _make_frames(2, size=(32, 32))
        gif = encode_gif(frames, loops=3)
        assert gif[:6] == b"GIF89a"
        assert b"NETSCAPE" in gif

    def test_zero_duration_defaults_to_100(self) -> None:
        frames = [(_solid(32, 32), 0)]
        gif = encode_gif(frames)
        decoded = Image.open(io.BytesIO(gif))
        decoded.seek(0)
        assert decoded.info.get("duration", 0) == 100


class TestEncodePngModeConversion:
    def test_rgb_frame_converted(self) -> None:
        img = Image.new("RGB", (32, 32), (255, 0, 0))
        frames = [(img, 0)]
        png = encode_png(frames)
        decoded = Image.open(io.BytesIO(png))
        assert decoded.mode == "RGBA"


class TestCenterCropSquare:
    def test_wide_image(self) -> None:
        from dmd.protocol.pipeline import _center_crop_square
        img = Image.new("RGBA", (100, 50), (255, 0, 0, 255))
        cropped = _center_crop_square(img)
        assert cropped.size == (50, 50)

    def test_tall_image(self) -> None:
        from dmd.protocol.pipeline import _center_crop_square
        img = Image.new("RGBA", (50, 100), (0, 255, 0, 255))
        cropped = _center_crop_square(img)
        assert cropped.size == (50, 50)

    def test_square_unchanged(self) -> None:
        from dmd.protocol.pipeline import _center_crop_square
        img = Image.new("RGBA", (64, 64), (0, 0, 255, 255))
        cropped = _center_crop_square(img)
        assert cropped.size == (64, 64)


class TestOverrideFpsEdgeCases:
    def test_very_high_fps(self) -> None:
        frames = _make_frames(1)
        out = override_fps(1000.0)(frames)
        assert out[0][1] == 1

    def test_very_low_fps(self) -> None:
        frames = _make_frames(1)
        out = override_fps(0.5)(frames)
        assert out[0][1] == 2000
