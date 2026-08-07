"""
protocol/gif.py — Animated GIF encoding for IDM LED display.

Two upload protocols are supported:

DIY / transient upload (confirmed working):
  1. Send enter_image_mode() command
  2. Sleep 50ms
  3. For each chunk in build_gif_chunks(gif_bytes):
         write_with_response(chunk)
         wait_for_ack()           # 05 00 01 00 01 per chunk
  4. Final ACK: 05 00 01 00 03   # transfer complete
  GIF plays immediately. Content is volatile — lost on power-off.

Slot / persistent upload (0x0003, experimental):
  1. Send program_mode([slot]) command  (0x8008)
  2. Send build_slot_gif_packet(gif_bytes, slot) as write-with-response
  3. Wait for ACK: response CMD=0x0003, RET=0x03
  GIF saved to internal flash slot. Persists across power-off.
  Use program_mode([slot1, slot2, ...]) to set the cycling playlist.

References:
  https://github.com/derkalle4/python3-idotmatrix-library  (gif.py — verified verbatim)
  https://github.com/8none1/idotmatrix
  https://github.com/sdolphin-JP/ipixel-ctrl/blob/main/docs/DeviceCommands.md
"""

from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageSequence

from dmd.protocol.image import DISPLAY_HEIGHT, DISPLAY_WIDTH

if TYPE_CHECKING:
    from dmd.protocol.color import ColorCorrection

_CHUNK_SIZE = 4096  # bytes of GIF data per app-level chunk
_HEADER_SIZE = 16
PERSISTENT_TIME_SIGN = 0x0500
PERSISTENT_GIF_TYPE = 0x06
# Slot index byte in persistent upload header (last byte of 9-byte header).
# Android app uses sequential values: 0x00, 0x01, 0x02, ... per save.
# Value 0x0d = volatile/preview (not persistent).
# First user save after factory reset = 0x00.
PERSISTENT_SLOT_FIRST = 0x00


def load_gif(
    path: str | Path,
    fps: float | None = None,
    correction: "ColorCorrection | None" = None,
    loops: int = 0,
) -> bytes:
    """Load a GIF file, resize all frames to display resolution, re-encode
    with disposal=2 (no ghosting).

    Delegates to the pipeline: ``load_frames | resize | correct | [fps] | encode_gif``.

    Args:
        path: Path to GIF file.
        fps: If given, override per-frame delay to achieve this frame rate.
             If None, preserve original frame durations.
        correction: Optional ColorCorrection applied per-frame before encoding.
        loops: GIF loop count. 0 = infinite (default, for show_gif).
               Use N > 0 when saving to a slot — device advances to next slot
               after N complete plays.

    Returns:
        Raw GIF file bytes ready to pass to build_gif_chunks() or build_slot_gif_packet().
    """
    from dmd.protocol.pipeline import gif_pipeline
    return gif_pipeline(correction=correction, fps=fps, loops=loops)(path)


def frames_to_gif(
    frames: list[Image.Image],
    fps: float = 6.7,
    correction: "ColorCorrection | None" = None,
) -> bytes:
    """Encode a list of PIL images as an infinite-loop GIF.

    Delegates to the pipeline: ``resize | correct | fps | encode_gif``.

    Args:
        frames: PIL images (any mode/size — will be resized to display resolution).
        fps: Frames per second.
        correction: Optional ColorCorrection applied per-frame before encoding.

    Returns:
        Raw GIF file bytes.
    """
    from dmd.protocol.pipeline import (
        resize,
        make_correct_stage,
        override_fps,
        encode_gif,
    )
    seq = [(f.convert("RGBA"), 0) for f in frames]
    seq = resize(seq)
    seq = make_correct_stage(correction)(seq)
    seq = override_fps(fps)(seq)
    return encode_gif(seq)


def _encode_gif(frames: list[Image.Image], durations: list[int], loops: int = 0) -> bytes:
    """Internal: encode PIL frames as GIF bytes.

    Args:
        loops: 0 = infinite loop (Netscape extension value 0). N > 0 = loop N times.
    """
    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        loop=loops,
        duration=durations,
        disposal=2,       # Restore to background — prevents frame ghosting
    )
    return buf.getvalue()


def build_gif_chunks(gif_data: bytes) -> list[bytes]:
    """Wrap GIF bytes in the IDM native-GIF upload framing.

    Unlike static image upload (streamed write-without-response), each GIF
    chunk is a discrete write-with-response, ACK-gated.

    Each chunk packet = 16-byte header + up to 4096 bytes of GIF data:

        [chunk_total_len: uint16 LE]  — len(gif_chunk) + 16
        [01 00]                       — GIF type marker
        [flag: uint8]                 — 0x00 first chunk, 0x02 continuation
        [gif_len: uint32 LE]          — total GIF file byte length
        [crc32: uint32 LE]            — CRC32 of entire GIF data
        [05 00 0d]                    — fixed trailer
        [gif_bytes: up to 4096 B]

    Source: derkalle4/python3-idotmatrix-library gif.py (verified verbatim)

    Args:
        gif_data: Raw GIF file bytes (infinite loop already encoded).

    Returns:
        List of chunk packets, one per write-with-response call.
    """
    gif_len_bytes = struct.pack("<I", len(gif_data))
    crc32_bytes = struct.pack("<I", zlib.crc32(gif_data) & 0xFFFFFFFF)

    raw_chunks = [gif_data[i : i + _CHUNK_SIZE] for i in range(0, len(gif_data), _CHUNK_SIZE)]
    packets: list[bytes] = []

    for i, chunk in enumerate(raw_chunks):
        flag = 0x02 if i > 0 else 0x00
        header = (
            struct.pack("<H", len(chunk) + _HEADER_SIZE)  # chunk_total_len
            + b"\x01\x00"                                  # GIF type marker
            + bytes([flag])                                # first/continuation
            + gif_len_bytes                                # total GIF size
            + crc32_bytes                                  # CRC32 of full GIF
            + b"\x05\x00\x0d"                             # fixed trailer
        )
        packets.append(header + chunk)

    return packets


def build_persistent_gif_chunks(
    gif_data: bytes,
    *,
    slot_index: int = 0,
    time_sign: int = PERSISTENT_TIME_SIGN,
    gif_type: int = PERSISTENT_GIF_TYPE,
) -> list[bytes]:
    """Build GIF upload chunks for confirmed persistent-save path.

    This uses the Android-save-trace header tail that finally reproduced a
    custom GIF surviving reboot on real hardware:

    - bytes 13-14 = `0x0500` (big-endian)
    - byte 15 = `slot_index` (0-based device slot; 0x0d = volatile/preview)

    The slot_index byte is the last byte of the 9-byte chunk header.
    Android app increments it per save: 0x00, 0x01, 0x02, ...
    Consecutive saves with the same slot_index overwrite each other.
    Different slot_index values are appended as separate rotation entries.

    Args:
        gif_data: Raw GIF bytes (infinite loop already encoded).
        slot_index: 0-based persistent slot index (0–254). Each GIF in a
            rotation must use a unique, incrementing value. Default 0.
        time_sign: 2-byte big-endian time signature. Default 0x0500.
        gif_type: Legacy parameter kept for compatibility. Ignored when
            slot_index is used explicitly.
    """
    gif_len = struct.pack("<I", len(gif_data))
    crc32 = struct.pack("<I", zlib.crc32(gif_data) & 0xFFFFFFFF)
    time_be = struct.pack(">H", time_sign & 0xFFFF)

    raw_chunks = [gif_data[i : i + _CHUNK_SIZE] for i in range(0, len(gif_data), _CHUNK_SIZE)]
    packets: list[bytes] = []

    for i, chunk in enumerate(raw_chunks):
        flag = 0x02 if i > 0 else 0x00
        header = (
            struct.pack("<H", len(chunk) + _HEADER_SIZE)
            + b"\x01\x00"
            + bytes([flag])
            + gif_len
            + crc32
            + time_be
            + bytes([slot_index & 0xFF])
        )
        packets.append(header + chunk)

    return packets


# Slot range constants (SCR_NO values from iPIXEL DeviceCommands.md)
SLOT_PRG_MIN = 0x01   # 1–100: persistent program/playlist slots
SLOT_PRG_MAX = 0x64
SLOT_DIY     = 0x65   # 101: transient DIY slot (volatile, show-now only)
SLOT_RMC_MIN = 0x6F   # 111–119: Remocon/remote slots 1–9
SLOT_RMC_MAX = 0x77


def build_slot_gif_packet(gif_data: bytes, slot: int) -> bytes:
    """Build a single packet to save a GIF to a persistent internal slot.

    Uses opcode 0x0003 (send_gif_data) from the iPIXEL protocol. The entire
    GIF is sent as one packet (no chunking — device handles it internally).

    Packet format (iPIXEL DeviceCommands.md, cmd 0x0003):

        [total_len: uint16 LE]
        [03 00]              — opcode
        [00]                 — fixed
        [gif_size: uint32 LE]
        [crc32: uint32 LE]
        [00]                 — fixed
        [slot: uint8]        — SCR_NO (0x01–0x64 for persistent PRG slots)
        [gif_bytes...]

    The device ACKs with: CMD=0x0003, RET=0x03 (OK) or other (NG).
    After ACK, content is shown and persisted to flash.

    .. warning::
        **Experimental.** Derived from iPIXEL protocol RE.
        Not confirmed live on iDotMatrix. Try with slot=1 first.

    Args:
        gif_data: Raw GIF bytes (use ``_encode_gif`` with ``loop=N`` for N plays per cycle).
        slot: Slot number. Use ``SLOT_PRG_MIN``–``SLOT_PRG_MAX`` (1–100) for persistent slots.

    Returns:
        Single bytes packet ready for write-with-response.
    """
    if not 1 <= slot <= 255:
        raise ValueError(f"Slot must be 1–255, got {slot}")

    data_size = len(gif_data)
    crc32_val = zlib.crc32(gif_data) & 0xFFFFFFFF

    payload = (
        bytes([0x00])                        # fixed
        + struct.pack("<I", data_size)        # GIF_SIZE_LE
        + struct.pack("<I", crc32_val)        # GIF_CRC32_LE
        + bytes([0x00])                       # fixed
        + bytes([slot])                       # SCR_NO
        + gif_data                            # raw GIF
    )

    total_len = 2 + 2 + len(payload)         # LEN + CMD + payload
    return (
        struct.pack("<H", total_len)          # LEN
        + struct.pack("<H", 0x0003)           # CMD
        + payload
    )


def make_playlist_gif(
    clips: list[bytes | list[Image.Image]],
    *,
    fps: float = 6.7,
    loops_per_clip: int = 3,
    correction: "ColorCorrection | None" = None,
) -> bytes:
    """Combine multiple GIF clips (or frame lists) into a single compound GIF.

    The compound GIF plays all clips sequentially and then loops the entire
    sequence forever. This is the **safe, confirmed-working** approach to
    achieving a multi-clip playlist on the device — no experimental slot
    commands needed.

    Each clip repeats ``loops_per_clip`` times before the sequence advances
    to the next clip, matching the iDot app's default 3-loops-per-item
    behaviour.

    Delegates per-clip decoding + resize + correction to the pipeline stages.

    Args:
        clips: List of clips. Each clip is either:
               - ``bytes``: raw GIF file bytes (will be decoded and re-encoded), or
               - ``list[Image.Image]``: PIL frame sequence (will be encoded at ``fps``).
        fps: Frame rate used for ``list[Image.Image]`` clips. Ignored for raw GIF clips
             (their original frame durations are preserved).
        loops_per_clip: How many times each clip repeats before advancing.
                        Matches iDot app default of 3.
        correction: Optional ColorCorrection applied to all frames.

    Returns:
        Raw GIF bytes ready to pass to ``Display.show_gif_bytes()`` or ``build_gif_chunks()``.

    Raises:
        ValueError: If clips is empty.
    """
    if not clips:
        raise ValueError("Cannot build playlist from empty clip list")

    from dmd.protocol.pipeline import (
        load_frames,
        resize,
        make_correct_stage,
        override_fps,
        encode_gif,
    )

    correct = make_correct_stage(correction)
    fps_stage = override_fps(fps)
    all_frames: list[Image.Image] = []
    all_durations: list[int] = []

    for clip in clips:
        if isinstance(clip, (bytes, bytearray)):
            seq = load_frames(io.BytesIO(clip))  # type: ignore[arg-type]
            seq = resize(seq)
            seq = correct(seq)
        else:
            seq = [(f.convert("RGBA"), 0) for f in clip]
            seq = resize(seq)
            seq = correct(seq)
            seq = fps_stage(seq)

        clip_images = [img for img, _ in seq]
        clip_durations = [dur for _, dur in seq]

        for _ in range(max(1, loops_per_clip)):
            all_frames.extend(clip_images)
            all_durations.extend(clip_durations)

    return _encode_gif(all_frames, all_durations)
