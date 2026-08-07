"""
protocol/commands.py — Control command packet builders for IDM LED display.

All functions return bytes ready to write to the BLE write characteristic.
No I/O, no PIL, no BLE — pure packet construction.

References:
  https://github.com/derkalle4/python3-idotmatrix-library
  https://github.com/8none1/idotmatrix
  https://github.com/cagcoach/ha-ipixel-color/blob/main/iPIXEL-Protocol-Documentation.md
"""

from __future__ import annotations

import struct
from datetime import datetime

from dmd.protocol.framing import packet


# ---------------------------------------------------------------------------
# Power / screen
# ---------------------------------------------------------------------------

def power_on() -> bytes:
    """Power on / screen on."""
    return packet(0x0107, b"\x01")


def power_off() -> bytes:
    """Power off / screen off."""
    return packet(0x0107, b"\x00")


def freeze_screen() -> bytes:
    """Freeze/unfreeze current frame."""
    return packet(0x0003)


def flip_screen(flipped: bool = True) -> bytes:
    """Rotate display 180°.

    Args:
        flipped: True = rotated, False = normal.
    """
    return packet(0x8006, bytes([1 if flipped else 0]))


def soft_reset_device() -> tuple[bytes, bytes]:
    """Soft-reset the device. Returns two packets that must both be sent.

    Usage::
        p1, p2 = soft_reset_device()
        await transport.write(p1)
        await transport.write(p2)
    """
    return (
        bytes.fromhex("04000380"),
        bytes.fromhex("0500048050"),
    )


def factory_reset_device() -> bytes:
    """Full factory reset.

    Irreversible. Clears persistent GIFs and restores factory defaults.
    """
    return bytes.fromhex("110002010c000102030405060708090a0b")

# ---------------------------------------------------------------------------
# Brightness
# ---------------------------------------------------------------------------

def set_brightness(level: int) -> bytes:
    """Set display brightness (0–100)."""
    if not 0 <= level <= 100:
        raise ValueError(f"Brightness must be 0–100, got {level}")
    return packet(0x8004, bytes([level]))


# ---------------------------------------------------------------------------
# Date / time
# ---------------------------------------------------------------------------

def set_time(dt: datetime | None = None) -> bytes:
    """Sync device clock to a datetime (defaults to now).

    Args:
        dt: datetime to sync to. Defaults to datetime.now().
    """
    if dt is None:
        dt = datetime.now()
    weekday = dt.weekday() + 1  # 1=Mon … 7=Sun
    return packet(
        0x8001,
        bytes([
            dt.year % 100,
            dt.month,
            dt.day,
            weekday,
            dt.hour,
            dt.minute,
            dt.second,
        ]),
    )


# ---------------------------------------------------------------------------
# Mode switching
# ---------------------------------------------------------------------------

def enter_image_mode() -> bytes:
    """Switch to image/GIF upload mode. Wait ~50ms after sending."""
    return packet(0x0104, b"\x01")


def exit_image_mode() -> bytes:
    """Exit image/GIF mode."""
    return packet(0x0104, b"\x00")


# ---------------------------------------------------------------------------
# Clock display
# ---------------------------------------------------------------------------

def show_clock(
    style: int = 0,
    show_date: bool = True,
    hour24: bool = True,
    r: int = 255,
    g: int = 255,
    b: int = 255,
) -> bytes:
    """Switch display to clock face.

    Args:
        style: Clock face style 0–7.
        show_date: Show date below time.
        hour24: 24-hour format (False = 12-hour AM/PM).
        r, g, b: Clock colour (0–255 each).

    Raises:
        ValueError: If style or colour values out of range.
    """
    if not 0 <= style <= 7:
        raise ValueError(f"Clock style must be 0–7, got {style}")
    if not 0 <= r <= 255:
        raise ValueError(f"r must be 0–255, got {r}")
    if not 0 <= g <= 255:
        raise ValueError(f"g must be 0–255, got {g}")
    if not 0 <= b <= 255:
        raise ValueError(f"b must be 0–255, got {b}")
    flags = style | (0x80 if show_date else 0) | (0x40 if hour24 else 0)
    return packet(0x0106, bytes([flags, r, g, b]))


# ---------------------------------------------------------------------------
# Fullscreen colour
# ---------------------------------------------------------------------------

def show_fullscreen_color(r: int, g: int, b: int) -> bytes:
    """Fill entire display with solid colour.

    Args:
        r, g, b: RGB colour (0–255 each).

    Raises:
        ValueError: If colour values out of range.
    """
    if not 0 <= r <= 255:
        raise ValueError(f"r must be 0–255, got {r}")
    if not 0 <= g <= 255:
        raise ValueError(f"g must be 0–255, got {g}")
    if not 0 <= b <= 255:
        raise ValueError(f"b must be 0–255, got {b}")
    return packet(0x0202, bytes([r, g, b]))


# ---------------------------------------------------------------------------
# Raw pixel / canvas
# ---------------------------------------------------------------------------

def set_pixel(x: int, y: int, r: int, g: int, b: int, a: int = 0xFF) -> bytes:
    """Draw a single pixel.

    Args:
        x, y: Coordinates (0–31 for 32×32 display).
        r, g, b: RGB colour (0–255 each).
        a: Alpha (default 0xFF).

    Raises:
        ValueError: If coordinates or colour values out of range.
    """
    if not 0 <= x <= 31:
        raise ValueError(f"x must be 0–31, got {x}")
    if not 0 <= y <= 31:
        raise ValueError(f"y must be 0–31, got {y}")
    if not 0 <= r <= 255:
        raise ValueError(f"r must be 0–255, got {r}")
    if not 0 <= g <= 255:
        raise ValueError(f"g must be 0–255, got {g}")
    if not 0 <= b <= 255:
        raise ValueError(f"b must be 0–255, got {b}")
    if not 0 <= a <= 255:
        raise ValueError(f"a must be 0–255, got {a}")
    return packet(0x0105, bytes([r, g, b, a, x, y]))


def clear_canvas(r: int = 0, g: int = 0, b: int = 0) -> bytes:
    """Fill canvas with solid colour.

    Raises:
        ValueError: If colour values out of range.
    """
    if not 0 <= r <= 255:
        raise ValueError(f"r must be 0–255, got {r}")
    if not 0 <= g <= 255:
        raise ValueError(f"g must be 0–255, got {g}")
    if not 0 <= b <= 255:
        raise ValueError(f"b must be 0–255, got {b}")
    return packet(0x0106, bytes([r, g, b]))


# ---------------------------------------------------------------------------
# Multi-slot storage and playlist (experimental — not confirmed live on IDM)
# ---------------------------------------------------------------------------
# Commands derived from iPIXEL protocol RE (same BLE UUIDs, same packet format).
# The iDot app likely uses these to implement persistent GIF playlists.
# See doc/protocol.md — "Multi-Slot Storage and Playlist" section.
#
# Slot number reference (SCR_NO from iPIXEL DeviceCommands.md):
#   0x01–0x64 (1–100)   : PRG slots — persistent flash storage
#   0x65      (101)     : DIY slot  — transient, volatile (show-now only)
#   0x6F–0x77 (111–119) : Remocon slots 1–9

def select_screen(slot: int) -> bytes:
    """Switch display to a stored content slot.

    Instantly shows content already loaded in that slot — no data transfer.
    Sends opcode 0x8007 with a 1-byte slot number.

    Args:
        slot: Slot number 1–9 (maps to internal SCR_NO).

    .. note::
        **Experimental.** Derived from iPIXEL protocol RE. Not confirmed live on iDotMatrix.
    """
    if not 1 <= slot <= 9:
        raise ValueError(f"Slot must be 1–9, got {slot}")
    return packet(0x8007, bytes([slot]))


def erase_data(slots: list[int] | None = None) -> bytes:
    """Erase content from stored PRG slots.

    Args:
        slots: List of slot numbers (1–100) to erase. Pass None or [] to erase ALL.

    .. note::
        **Experimental.** Derived from iPIXEL protocol RE. Not confirmed live on iDotMatrix.
    """
    if not slots:
        # count=0 means erase all
        return packet(0x0102, b"\x00\x00")
    for s in slots:
        if not 1 <= s <= 255:
            raise ValueError(f"Slot must be 1–255, got {s}")
    count_bytes = struct.pack("<H", len(slots))
    return packet(0x0102, count_bytes + bytes(slots))


def program_mode(slots: list[int]) -> bytes:
    """Set the device into autonomous playlist/cycle mode.

    **Send this BEFORE uploading GIFs to slots** (per iPIXEL init sequence:
    set_prg_mode → send_gif_data).

    Device cycles through the given slots in order. Each slot's GIF plays
    according to its own GIF loop count metadata before advancing.
    Encode GIFs with ``loop=N`` (N > 0) for N repetitions per slot,
    or ``loop=0`` for infinite (device never advances past that slot).

    Args:
        slots: Ordered list of slot numbers (1–100) to cycle through.

    .. note::
        **Experimental.** Derived from iPIXEL protocol RE. Not confirmed live on iDotMatrix.
        Slots must have been previously uploaded via ``build_slot_gif_packet()``.
    """
    if not slots:
        raise ValueError("program_mode requires at least one slot")
    for s in slots:
        if not 1 <= s <= 255:
            raise ValueError(f"Slot must be 1–255, got {s}")
    count_bytes = struct.pack("<H", len(slots))
    return packet(0x8008, count_bytes + bytes(slots))
