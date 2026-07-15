"""Operator script: select bank before each persistent save."""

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
DEFAULT_BANKS = [1, 2, 3]


async def _list_slots(display: Display) -> list[int]:
    slots = await display.list_slots()
    print(f"slots={slots} count={len(slots)}")
    return slots


async def run(mac: str, gifs: list[Path], banks: list[int], *, pause: float, loops: int) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    async with Display(mac) as display:
        print("== pre-save probe ==")
        await _list_slots(display)

        for index, (bank, gif) in enumerate(zip(banks, gifs, strict=True), start=1):
            print(f"== step {index}/{len(gifs)}: select bank {bank}, save {gif} ==")
            await display.memory_show(bank)
            await asyncio.sleep(pause)
            await display.save_gif_to_rotation(gif, slot=1, loops=loops)
            await asyncio.sleep(pause)
            await _list_slots(display)

        print("== final probe ==")
        await _list_slots(display)


def main() -> None:
    parser = argparse.ArgumentParser(description="Select bank before each persistent save")
    parser.add_argument("--mac", default=MAC)
    parser.add_argument("--gif", action="append", type=Path, dest="gifs")
    parser.add_argument("--bank", action="append", type=int, dest="banks")
    parser.add_argument("--pause", type=float, default=0.5, help="Seconds to wait after select/save")
    parser.add_argument("--loops", type=int, default=3, help="GIF loop count to encode")
    args = parser.parse_args()

    gifs = args.gifs if args.gifs else DEFAULT_GIFS
    banks = args.banks if args.banks else DEFAULT_BANKS
    if len(gifs) != 3:
        raise SystemExit(f"Need exactly 3 GIFs, got {len(gifs)}")
    if len(banks) != 3:
        raise SystemExit(f"Need exactly 3 banks, got {len(banks)}")
    if any(bank < 1 or bank > 9 for bank in banks):
        raise SystemExit(f"Banks must be 1..9, got {banks}")

    asyncio.run(run(args.mac, gifs, banks, pause=args.pause, loops=args.loops))


if __name__ == "__main__":
    main()
