"""
protocol/image.py — Static image encoding for IDM LED display.

Converts any PIL-readable image to a PNG payload suitable for upload.

Upload protocol:
  1. Send enter_image_mode() command
  2. Sleep 50ms
  3. Write build_image_payload(png_bytes) in ≤512-byte BLE writes
  4. Wait for ACK notify

References:
  https://github.com/derkalle4/python3-idotmatrix-library
  https://github.com/fbnlrz/homeyidotmatrix
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image

# Confirmed display resolution (live-verified on IDM-2E1463)
DISPLAY_WIDTH = 32
DISPLAY_HEIGHT = 32

_CHUNK_SIZE = 4096  # bytes of PNG data per app-level chunk


def load_png(path: str | Path) -> bytes:
    """Load any image file, resize to display resolution, encode as PNG bytes.

    Delegates to the pipeline: ``load_image | resize | encode_png``.

    Args:
        path: Path to image (PNG, JPEG, BMP, etc.).

    Returns:
        Raw PNG file bytes at 32×32 resolution.
    """
    from dmd.protocol.pipeline import (
        load_image,
        resize,
        encode_png,
    )
    return encode_png(resize(load_image(path)))


def pil_to_png(img: Image.Image) -> bytes:
    """Convert a PIL image to 32×32 RGBA PNG bytes.

    Delegates to the pipeline: ``resize | encode_png`` (single-frame).

    Args:
        img: Any PIL image (any mode, any size).

    Returns:
        Raw PNG file bytes at display resolution.
    """
    from dmd.protocol.pipeline import resize, encode_png
    return encode_png(resize([(img.convert("RGBA"), 0)]))


def build_image_payload(png_data: bytes) -> bytes:
    """Wrap PNG bytes in the IDM image-upload framing.

    The device expects PNG bytes (NOT raw RGBA), preceded by a 9-byte
    per-chunk header. The full stream is written without response;
    the BLE layer handles MTU fragmentation.

    Header per chunk:
        [idk: int16 LE] [00 00] [flag: uint8] [png_len: uint32 LE] [chunk_bytes]

    Where:
        idk     = len(png_data) + number_of_chunks  (signed int16 LE)
        flag    = 0x00 for first chunk, 0x02 for continuation
        png_len = total PNG byte length (uint32 LE)

    Source: derkalle4/python3-idotmatrix-library (image.py), confirmed fbnlrz/homeyidotmatrix

    Args:
        png_data: Raw PNG file bytes at display resolution.

    Returns:
        Concatenated byte stream: all framed chunks ready for streaming writes.
    """
    chunks = [png_data[i : i + _CHUNK_SIZE] for i in range(0, len(png_data), _CHUNK_SIZE)]
    idk_bytes = struct.pack("<h", len(png_data) + len(chunks))
    png_len_bytes = struct.pack("<I", len(png_data))

    out = bytearray()
    for i, chunk in enumerate(chunks):
        flag = 0x02 if i > 0 else 0x00
        out += idk_bytes + b"\x00\x00" + bytes([flag]) + png_len_bytes + chunk
    return bytes(out)
