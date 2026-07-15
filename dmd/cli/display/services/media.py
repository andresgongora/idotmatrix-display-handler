from __future__ import annotations

from pathlib import Path

from dmd.cli.display.services.connect import make_display


async def show_image(mac: str, path: Path, *, correction: bool) -> None:
    async with make_display(mac, correction=correction) as display:
        await display.show_image(path)


async def show_gif(mac: str, path: Path, *, fps: float | None, correction: bool) -> None:
    async with make_display(mac, correction=correction) as display:
        await display.show_gif_now(path, fps=fps)
