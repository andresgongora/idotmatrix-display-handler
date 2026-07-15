from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from dmd.cli.animation.services import build
from dmd.cli.common.console import info, success
from dmd.cli.common.options import ExistingPathArg, OutputPathOption

app = typer.Typer(help="Animation and media-prep only. No BLE/device control.", no_args_is_help=True)
gif_app = typer.Typer(help="Build GIFs from frames.", no_args_is_help=True)
playlist_app = typer.Typer(help="Build compound playlist GIFs.", no_args_is_help=True)
app.add_typer(gif_app, name="gif")
app.add_typer(playlist_app, name="playlist")


@app.command("resize")
def resize_command(source: ExistingPathArg, output: OutputPathOption) -> None:
    build.resize_media(source, output)
    success(f"Resized artifact written: {output}")


@app.command("inspect")
def inspect_command(path: ExistingPathArg) -> None:
    meta = build.inspect_media(path)
    for key, value in meta.items():
        info(f"{key}: {value}")


@gif_app.command("build")
def gif_build_command(
    frames: Annotated[list[Path], typer.Argument(exists=True, dir_okay=False, readable=True)],
    output: OutputPathOption,
    fps: Annotated[float, typer.Option("--fps", min=0.1)] = 6.7,
) -> None:
    build.build_gif(frames, output, fps=fps)
    success(f"GIF built: {output}")


@playlist_app.command("build")
def playlist_build_command(
    clips: Annotated[list[Path], typer.Argument(exists=True, dir_okay=False, readable=True)],
    output: OutputPathOption,
    fps: Annotated[float, typer.Option("--fps", min=0.1)] = 6.7,
    loops: Annotated[int, typer.Option("--loops", min=1)] = 3,
) -> None:
    build.build_playlist(clips, output, fps=fps, loops_per_clip=loops)
    success(f"Playlist GIF built: {output}")
