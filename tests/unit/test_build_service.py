"""
Unit tests for cli/animation/services/build.py — no hardware, no BLE.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from dmd.cli.animation.services.build import (
    resize_media,
    build_gif,
    build_playlist,
    inspect_media,
)


def _make_gif(path: Path, n: int = 3, size: tuple = (64, 64)) -> None:
    frames = [Image.new("RGBA", size, (i * 40, 0, 0, 255)) for i in range(n)]
    frames[0].save(
        path, format="GIF", save_all=True, append_images=frames[1:],
        loop=0, duration=[100] * n, disposal=2,
    )


class TestResizeMedia:
    def test_png_input(self, tmp_path: Path) -> None:
        src = tmp_path / "src.png"
        dst = tmp_path / "out.png"
        Image.new("RGBA", (100, 100), (255, 0, 0, 255)).save(src)
        resize_media(src, dst)
        assert dst.exists()
        assert Image.open(dst).size == (32, 32)

    def test_gif_input(self, tmp_path: Path) -> None:
        src = tmp_path / "anim.gif"
        dst = tmp_path / "out.gif"
        _make_gif(src, n=3, size=(64, 64))
        resize_media(src, dst)
        assert dst.exists()
        result = Image.open(dst)
        assert result.size == (32, 32)
        assert result.n_frames == 3

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        src = tmp_path / "src.png"
        dst = tmp_path / "sub" / "dir" / "out.png"
        Image.new("RGBA", (64, 64)).save(src)
        resize_media(src, dst)
        assert dst.exists()


class TestBuildGif:
    def test_builds_gif_from_frames(self, tmp_path: Path) -> None:
        f1 = tmp_path / "a.png"
        f2 = tmp_path / "b.png"
        out = tmp_path / "anim.gif"
        Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(f1)
        Image.new("RGBA", (32, 32), (0, 255, 0, 255)).save(f2)
        build_gif([f1, f2], out, fps=10.0)
        assert out.exists()
        assert out.read_bytes()[:6] == b"GIF89a"

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        f1 = tmp_path / "a.png"
        out = tmp_path / "sub" / "anim.gif"
        Image.new("RGBA", (32, 32)).save(f1)
        build_gif([f1], out, fps=5.0)
        assert out.exists()


class TestBuildPlaylist:
    def test_builds_playlist(self, tmp_path: Path) -> None:
        clip1 = tmp_path / "a.gif"
        clip2 = tmp_path / "b.gif"
        out = tmp_path / "playlist.gif"
        _make_gif(clip1, n=2)
        _make_gif(clip2, n=3)
        build_playlist([clip1, clip2], out, fps=6.7, loops_per_clip=1)
        assert out.exists()
        result = Image.open(out)
        assert result.n_frames == 5

    def test_non_gif_raises(self, tmp_path: Path) -> None:
        png = tmp_path / "not_a_gif.png"
        out = tmp_path / "playlist.gif"
        Image.new("RGBA", (32, 32)).save(png)
        with pytest.raises(ValueError, match="GIF"):
            build_playlist([png], out, fps=6.7, loops_per_clip=1)

    def test_loops_per_clip(self, tmp_path: Path) -> None:
        clip = tmp_path / "a.gif"
        out = tmp_path / "playlist.gif"
        _make_gif(clip, n=2)
        build_playlist([clip], out, fps=6.7, loops_per_clip=3)
        result = Image.open(out)
        assert result.n_frames == 6


class TestInspectMedia:
    def test_still_image(self, tmp_path: Path) -> None:
        p = tmp_path / "img.png"
        Image.new("RGBA", (64, 48), (255, 0, 0, 255)).save(p)
        meta = inspect_media(p)
        assert meta["width"] == 64
        assert meta["height"] == 48
        assert meta["frames"] == 1
        assert meta["durations_ms"] == []

    def test_animated_gif(self, tmp_path: Path) -> None:
        p = tmp_path / "anim.gif"
        _make_gif(p, n=4)
        meta = inspect_media(p)
        assert meta["frames"] == 4
        assert len(meta["durations_ms"]) == 4
        assert all(d == 100 for d in meta["durations_ms"])

    def test_format_field(self, tmp_path: Path) -> None:
        p = tmp_path / "img.png"
        Image.new("RGBA", (32, 32)).save(p)
        meta = inspect_media(p)
        assert meta["format"] == "PNG"

    def test_mode_field(self, tmp_path: Path) -> None:
        p = tmp_path / "img.png"
        Image.new("RGBA", (32, 32)).save(p)
        meta = inspect_media(p)
        assert meta["mode"] == "RGBA"

    def test_path_field(self, tmp_path: Path) -> None:
        p = tmp_path / "img.png"
        Image.new("RGBA", (32, 32)).save(p)
        meta = inspect_media(p)
        assert meta["path"] == str(p)
