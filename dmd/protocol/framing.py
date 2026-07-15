"""
protocol/framing.py — Low-level packet framing for IDM LED display.

All control commands share a common wire format:
    [length_lo, length_hi, cmd_lo, cmd_hi, ...payload]

- length  (uint16 LE): total packet size including these 2 bytes
- cmd     (uint16 LE): opcode
- payload: command-specific bytes (0 or more)

Image/GIF upload use different custom framing — see image.py and gif.py.
"""

from __future__ import annotations

import struct


def packet(cmd: int, payload: bytes = b"") -> bytes:
    """Build a framed command packet.

    Args:
        cmd: 16-bit command opcode.
        payload: Command payload bytes.

    Returns:
        Complete packet: [len_lo, len_hi, cmd_lo, cmd_hi, *payload]
    """
    total_len = 4 + len(payload)
    return struct.pack("<HH", total_len, cmd) + payload
