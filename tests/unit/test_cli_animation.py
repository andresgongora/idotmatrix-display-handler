from __future__ import annotations

from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from dmd.cli.animation.app import app

runner = CliRunner()


def test_animation_help_lists_core_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "resize" in result.stdout
    assert "inspect" in result.stdout
    assert "gif" in result.stdout
    assert "playlist" in result.stdout


def test_resize_command_writes_output(tmp_path: Path) -> None:
    src = tmp_path / "src.png"
    dst = tmp_path / "out.png"
    Image.new("RGBA", (64, 48), (255, 0, 0, 255)).save(src)

    result = runner.invoke(app, ["resize", str(src), "--out", str(dst)])

    assert result.exit_code == 0
    assert dst.exists()
    assert Image.open(dst).size == (32, 32)


def test_gif_build_command_writes_output(tmp_path: Path) -> None:
    frame1 = tmp_path / "a.png"
    frame2 = tmp_path / "b.png"
    out = tmp_path / "anim.gif"
    Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(frame1)
    Image.new("RGBA", (32, 32), (0, 255, 0, 255)).save(frame2)

    result = runner.invoke(
        app,
        ["gif", "build", str(frame1), str(frame2), "--out", str(out), "--fps", "10"],
    )

    assert result.exit_code == 0
    assert out.exists()
    assert out.read_bytes()[:6] == b"GIF89a"


def test_gif_build_help_has_no_color_correction_flags() -> None:
    result = runner.invoke(app, ["gif", "build", "--help"])

    assert result.exit_code == 0
    assert "--correction" not in result.stdout
    assert "--no-correction" not in result.stdout


def test_inspect_command_still_image(tmp_path: Path) -> None:
    p = tmp_path / "img.png"
    Image.new("RGBA", (64, 48), (255, 0, 0, 255)).save(p)
    result = runner.invoke(app, ["inspect", str(p)])
    assert result.exit_code == 0
    assert "width: 64" in result.stdout
    assert "height: 48" in result.stdout


def test_inspect_command_animated_gif(tmp_path: Path) -> None:
    p = tmp_path / "anim.gif"
    frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(3)]
    frames[0].save(
        p, format="GIF", save_all=True, append_images=frames[1:],
        loop=0, duration=[100] * 3, disposal=2,
    )
    result = runner.invoke(app, ["inspect", str(p)])
    assert result.exit_code == 0
    assert "frames: 3" in result.stdout


def test_playlist_build_command(tmp_path: Path) -> None:
    clip1 = tmp_path / "a.gif"
    clip2 = tmp_path / "b.gif"
    out = tmp_path / "playlist.gif"
    for clip_path in [clip1, clip2]:
        frames = [Image.new("RGBA", (32, 32), (i * 80, 0, 0, 255)) for i in range(2)]
        frames[0].save(
            clip_path, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100, 100], disposal=2,
        )
    result = runner.invoke(
        app,
        ["playlist", "build", str(clip1), str(clip2), "--out", str(out), "--loops", "1"],
    )
    assert result.exit_code == 0
    assert out.exists()
    assert out.read_bytes()[:6] == b"GIF89a"


def test_playlist_build_help() -> None:
    result = runner.invoke(app, ["playlist", "build", "--help"])
    assert result.exit_code == 0
    assert "--loops" in result.stdout
    assert "--fps" in result.stdout


def test_gif_help() -> None:
    result = runner.invoke(app, ["gif", "--help"])
    assert result.exit_code == 0
    assert "build" in result.stdout


def test_playlist_help() -> None:
    result = runner.invoke(app, ["playlist", "--help"])
    assert result.exit_code == 0
    assert "build" in result.stdout
