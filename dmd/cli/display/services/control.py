from __future__ import annotations

from datetime import datetime

from dmd.cli.display.services.connect import make_display


async def power(mac: str, state: str) -> None:
    async with make_display(mac) as display:
        if state == "on":
            await display.power_on()
        else:
            await display.power_off()


async def brightness(mac: str, level: int) -> None:
    async with make_display(mac) as display:
        await display.set_brightness(level)


async def clock(
    mac: str,
    *,
    style: int,
    show_date: bool,
    hour24: bool,
    red: int,
    green: int,
    blue: int,
    sync_time: bool,
) -> None:
    async with make_display(mac) as display:
        if sync_time:
            await display.sync_time(datetime.now())
        await display.show_clock(
            style=style,
            show_date=show_date,
            hour24=hour24,
            r=red,
            g=green,
            b=blue,
        )


async def flip(mac: str, flipped: bool) -> None:
    async with make_display(mac) as display:
        await display.flip_screen(flipped)


async def freeze(mac: str) -> None:
    async with make_display(mac) as display:
        await display.freeze_screen()


async def soft_reset(mac: str) -> None:
    async with make_display(mac) as display:
        await display.soft_reset()


async def factory_reset(mac: str) -> None:
    async with make_display(mac) as display:
        await display.factory_reset()


async def fullscreen_color(mac: str, red: int, green: int, blue: int) -> None:
    async with make_display(mac) as display:
        await display.show_fullscreen_color(red, green, blue)
