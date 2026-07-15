"""Replay confirmed persistent-save flow for Doomguy GIF."""

from __future__ import annotations

import argparse
import asyncio
import struct
import zlib
from pathlib import Path

from dmd.hal.ble import BLEDisplay
from dmd.protocol.color import ColorCorrection
from dmd.protocol.gif import load_gif

import os

MAC = os.environ.get("DMD_MAC")  # set in local.env or pass --mac
GIF_PATH = Path("assets/doomguy_walk.gif")
MODE_ON = bytes([5, 0, 4, 1, 1])
MODE_OFF = bytes([5, 0, 4, 1, 0])
CHUNK_SIZE = 4096
HEADER_SIZE = 16
TIME_SIGN = 0x0500
GIF_TYPE = 0x06


def build_chunks(gif_data: bytes) -> list[bytes]:
    gif_len = struct.pack("<I", len(gif_data))
    crc32 = struct.pack("<I", zlib.crc32(gif_data) & 0xFFFFFFFF)
    time_be = struct.pack(">H", TIME_SIGN)
    chunks = [gif_data[i : i + CHUNK_SIZE] for i in range(0, len(gif_data), CHUNK_SIZE)]
    packets = []
    for i, chunk in enumerate(chunks):
        flag = 0x02 if i > 0 else 0x00
        header = (
            struct.pack("<H", len(chunk) + HEADER_SIZE)
            + b"\x01\x00"
            + bytes([flag])
            + gif_len
            + crc32
            + time_be
            + bytes([GIF_TYPE])
        )
        packets.append(header + chunk)
    return packets


async def run(mac: str, gif_path: Path) -> None:
    gif_bytes = load_gif(gif_path, correction=ColorCorrection.idm_calibrated(), loops=0)
    chunks = build_chunks(gif_bytes)
    transport = BLEDisplay(mac)
    await transport.connect()
    try:
        print(f"GIF bytes: {len(gif_bytes)} chunks: {len(chunks)} tail=05 00 06")
        await transport.write(MODE_ON)
        await asyncio.sleep(0.05)
        for index, chunk in enumerate(chunks, 1):
            print(f"chunk {index}/{len(chunks)} len={len(chunk)}")
            await transport.write_stream(chunk)
            ack = await transport.wait_ack(timeout=10.0)
            print(f" chunk ack: {ack.hex()}")
        await transport.write(MODE_OFF)
        try:
            ack = await transport.wait_ack(timeout=2.0)
            print(f" post-mode ack: {ack.hex()}")
        except TimeoutError:
            print(" post-mode ack: TIMEOUT")
    finally:
        await transport.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay confirmed persistent-save Doomguy flow")
    parser.add_argument("--mac", default=MAC)
    parser.add_argument("--gif", type=Path, default=GIF_PATH)
    args = parser.parse_args()
    asyncio.run(run(args.mac, args.gif))


if __name__ == "__main__":
    main()
