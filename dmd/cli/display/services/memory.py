from __future__ import annotations

from pathlib import Path

from dmd.cli.display.services.connect import make_display


async def save(mac: str, path: Path, slot: int, *, fps: float | None, loops: int) -> None:
    async with make_display(mac) as display:
        await display.save_gif_to_rotation(path, slot=slot, fps=fps, loops=loops)


async def show(mac: str, slot: int) -> None:
    async with make_display(mac) as display:
        await display.memory_show(slot)


async def list_slots(mac: str) -> list[int]:
    async with make_display(mac) as display:
        return await display.list_slots()


async def clear(mac: str, slot: int) -> None:
    async with make_display(mac) as display:
        await display.memory_clear(slot)


async def clear_all(mac: str) -> None:
    async with make_display(mac) as display:
        await display.memory_clear_all()
