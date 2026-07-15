from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageSequence

from dmd.tools.calibration.correct_gif import correct_gif


def _make_source_gif(path: Path) -> None:
    frame1 = Image.new("RGBA", (32, 32), (64, 64, 64, 255))
    frame2 = Image.new("RGBA", (32, 32), (128, 32, 96, 255))
    frame1.save(path, format="GIF", save_all=True, append_images=[frame2], loop=0, duration=[100, 200])


def test_correct_gif_writes_device_corrected_artifact(tmp_path: Path) -> None:
    src = tmp_path / "src.gif"
    out = tmp_path / "out.gif"
    _make_source_gif(src)

    correct_gif(src, out)

    assert out.exists()
    assert out.read_bytes()[:6] == b"GIF89a"

    image = Image.open(out)
    try:
        assert image.size == (32, 32)
        assert getattr(image, "n_frames", 1) == 2
        frame0 = next(ImageSequence.Iterator(image)).convert("RGBA")
        assert frame0.getpixel((0, 0)) != (64, 64, 64, 255)
    finally:
        image.close()
