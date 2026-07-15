"""Operator script: save three GIFs sequentially for persistent-rotation testing."""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from dmd import Display

import os

MAC = os.environ.get("DMD_MAC")  # set in local.env or pass --mac
DEFAULT_GIFS = [
    Path("assets/doomguy_walk.gif"),
    Path("assets/sEBdjxh.gif"),
    Path("assets/GDBbHTQ.gif"),
]


async def _list_slots(display: Display) -> list[int]:
    slots = await display.list_slots()
    print(f"slots={slots} count={len(slots)}")
    return slots


async def run(mac: str, gifs: list[Path], *, pause: float, loops: int) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    async with Display(mac) as display:
        print("== pre-save probe ==")
        await _list_slots(display)

        for index, gif in enumerate(gifs, start=1):
            print(f"== save {index}/{len(gifs)}: {gif} ==")
            await display.save_gif_to_rotation(gif, slot=1, loops=loops)
            await asyncio.sleep(pause)
            await _list_slots(display)

        print("== final probe ==")
        await _list_slots(display)


def main() -> None:
    parser = argparse.ArgumentParser(description="Save three GIFs sequentially for rotation testing")
    parser.add_argument("--mac", default=MAC)
    parser.add_argument("--gif", action="append", type=Path, dest="gifs")
    parser.add_argument("--pause", type=float, default=0.5, help="Seconds to wait after each save")
    parser.add_argument("--loops", type=int, default=3, help="GIF loop count to encode")
    args = parser.parse_args()

    gifs = args.gifs if args.gifs else DEFAULT_GIFS
    if len(gifs) != 3:
        raise SystemExit(f"Need exactly 3 GIFs, got {len(gifs)}")

    asyncio.run(run(args.mac, gifs, pause=args.pause, loops=args.loops))


if __name__ == "__main__":
    main()
