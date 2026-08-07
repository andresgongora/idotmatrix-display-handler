"""
dmd/display.py — High-level Display API.

Primary interface for controlling the IDM LED pixel display.
Composes the BLE transport (hal.ble) with protocol encoders (protocol.*).

Usage::

    from dmd import Display

    async with Display("<your-mac>") as d:
        # Volatile display: show now, lost on reboot, not added to rotation
        await d.set_brightness(80)
        await d.show_image("photo.png")       # static image
        await d.show_gif_now("anim.gif")      # native GIF, loops forever until reboot/power-off
        await d.show_frames([img1, img2], fps=10)  # PIL frames → GIF → device
        await d.show_clock()
        await d.show_fullscreen_color(255, 128, 0)
        await d.power_on()
        await d.power_off()

        # Persistent rotation: survives reboot, button cycles entries
        await d.save_gif_to_rotation("anim.gif", slot=1)
        await d.memory_show(slot=3)
        await d.list_slots()
        await d.memory_clear(slot=1)
        await d.factory_reset()                # full wipe back to factory defaults

Restoration::

    # Device does NOT persist volatile content across power loss.
    # Call restore() after reconnecting to re-send last volatile content.
    async with Display(mac) as d:
        await d.show_gif_now("anim.gif")

    async with Display(mac) as d:
        await d.restore()

Note: Rotation-saved content persists automatically and does not need restore().
Calibration is automatic (uses latest ColorCorrection.idm_calibrated()).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from pathlib import Path

from PIL import Image

from dmd.hal.ble import BLEDisplay
from dmd.protocol import commands
from dmd.protocol.color import ColorCorrection
from dmd.protocol.gif import (
    build_gif_chunks,
    build_persistent_gif_chunks,
    frames_to_gif,
    load_gif,
    make_playlist_gif,
    SLOT_PRG_MAX,
    SLOT_PRG_MIN,
)
from dmd.protocol.image import build_image_payload, load_png, pil_to_png

logger = logging.getLogger(__name__)

_PNG_WRITE_DELAY = 0.05   # seconds between enter_image_mode and payload


class Display:
    """High-level async API for the IDM LED pixel display.

    Supports both volatile show-now paths and persistent rotation paths.
    Color correction is applied automatically using the latest calibration.

    Args:
        mac: Bluetooth MAC address of the display.
        correction: Optional ColorCorrection to apply to all images/GIFs.
                    Defaults to ColorCorrection.idm_calibrated() (recommended).
                    Pass ColorCorrection.neutral() to disable correction.
    """

    def __init__(
        self,
        mac: str,
        *,
        correction: ColorCorrection | None = None,
    ) -> None:
        self._transport = BLEDisplay(mac)
        # Auto-load production calibration if not overridden
        if correction is None:
            self.correction = ColorCorrection.idm_calibrated()
        else:
            self.correction = correction
        # last-shown state for restore() — volatile operations only
        self._last_action: str | None = None
        self._last_gif_bytes: bytes | None = None
        self._last_image_png: bytes | None = None

    # -- context manager --------------------------------------------------

    async def __aenter__(self) -> "Display":
        await self._transport.connect()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._transport.disconnect()

    async def connect(self) -> None:
        await self._transport.connect()

    async def disconnect(self) -> None:
        await self._transport.disconnect()

    @property
    def is_connected(self) -> bool:
        return self._transport.is_connected

    # -- power / screen ---------------------------------------------------

    async def power_on(self) -> None:
        """Power on / wake screen."""
        await self._transport.write(commands.power_on())

    async def power_off(self) -> None:
        """Power off / blank screen."""
        await self._transport.write(commands.power_off())

    async def set_brightness(self, level: int) -> None:
        """Set brightness 0–100."""
        await self._transport.write(commands.set_brightness(level))

    async def flip_screen(self, flipped: bool = True) -> None:
        """Rotate display 180°."""
        await self._transport.write(commands.flip_screen(flipped))

    async def freeze_screen(self) -> None:
        """Freeze/unfreeze current frame."""
        await self._transport.write(commands.freeze_screen())

    async def soft_reset(self) -> None:
        """Soft-reset device.

        Safe troubleshooting reset. Preserves stored content.
        """
        p1, p2 = commands.soft_reset_device()
        await self._transport.write(p1)
        await self._transport.write(p2)

    async def factory_reset(self) -> None:
        """Full factory reset.

        Irreversible. Clears persistent GIFs and restores factory defaults.
        """
        await self._transport.write(commands.factory_reset_device())

    # -- clock / time -----------------------------------------------------

    async def sync_time(self, dt: datetime | None = None) -> None:
        """Sync device clock. Defaults to current system time."""
        await self._transport.write(commands.set_time(dt))

    async def show_clock(
        self,
        style: int = 0,
        show_date: bool = True,
        hour24: bool = True,
        r: int = 255,
        g: int = 255,
        b: int = 255,
    ) -> None:
        """Switch display to built-in clock face.

        Args:
            style: Clock face style 0–7.
            show_date: Show date below time.
            hour24: 24-hour format (False = 12-hour AM/PM).
            r, g, b: Clock colour.
        """
        await self._transport.write(commands.show_clock(style, show_date, hour24, r, g, b))
        self._last_action = "clock"

    # -- fullscreen colour ------------------------------------------------

    async def show_fullscreen_color(self, r: int, g: int, b: int) -> None:
        """Fill entire display with a solid colour."""
        await self._transport.write(commands.show_fullscreen_color(r, g, b))
        self._last_action = "color"

    # -- static image -----------------------------------------------------

    async def show_image(self, source: str | Path | Image.Image) -> None:
        """Upload and display a static image.

        Accepts a file path (any PIL-supported format) or a PIL Image object.
        Resized to 32×32 and encoded as PNG. Color correction applied (auto-loaded).

        Args:
            source: File path or PIL Image.
        """
        img: Image.Image
        if isinstance(source, Image.Image):
            img = source
        else:
            with Image.open(source) as opened:
                img = opened.copy()

        img = self.correction.apply(img)

        png = pil_to_png(img)
        self._last_image_png = png
        self._last_action = "image"

        logger.info("Uploading image (%d PNG bytes)...", len(png))
        await self._send_image_payload(build_image_payload(png))

    async def _send_image_payload(self, payload: bytes) -> None:
        await self._transport.write(commands.enter_image_mode())
        await asyncio.sleep(_PNG_WRITE_DELAY)
        await self._transport.write_stream(payload)
        try:
            await self._transport.wait_ack(timeout=5.0)
            logger.info("Image upload complete")
        except TimeoutError:
            logger.warning("No ACK — image may still be displayed")

    # -- animated GIF -----------------------------------------------------

    async def show_gif_now(self, source: str | Path, *, fps: float | None = None) -> None:
        """Upload volatile GIF preview.

        Shows immediately. Not saved to persistent rotation. Lost on reboot.

        Color correction applied per-frame if set.

        Args:
            source: Path to GIF file.
            fps: Override frame rate. None = preserve original durations.
        """
        gif_bytes = load_gif(source, fps=fps, correction=self.correction)
        await self._upload_gif(gif_bytes)

    async def show_gif_bytes(self, gif_bytes: bytes) -> None:
        """Upload pre-encoded GIF bytes for native device animation.

        Useful when GIF is already in memory (e.g. from make_playlist_gif).

        Args:
            gif_bytes: Raw GIF file bytes (loop=0 already encoded).
        """
        await self._upload_gif(gif_bytes)

    async def show_frames(self, frames: list[Image.Image], fps: float = 6.7) -> None:
        """Build a GIF from PIL images and upload for native device animation.

        Args:
            frames: List of PIL images (any mode/size).
            fps: Animation frame rate.
        """
        if self.correction is not None:
            frames = [self.correction.apply(f) for f in frames]
        gif_bytes = frames_to_gif(frames, fps=fps)
        await self._upload_gif(gif_bytes)

    async def show_playlist(
        self,
        clips: list[str | Path | bytes | list[Image.Image]],
        *,
        fps: float = 6.7,
        loops_per_clip: int = 3,
    ) -> None:
        """Upload multiple GIF clips as a compound playlist GIF.

        Combines all clips into a single GIF that plays each clip
        ``loops_per_clip`` times before advancing, then loops the whole
        sequence forever. This matches the iDot app's default playlist
        behaviour (3 loops per item).

        This is the **safe, confirmed-working** approach — it uses the
        standard single GIF upload, no experimental slot commands.

        Args:
            clips: List of clips. Each clip may be:
                   - a file path (str/Path) to a GIF file,
                   - raw GIF bytes, or
                   - a list of PIL Image frames.
            fps: Frame rate for PIL image clips (ignored for GIF files).
            loops_per_clip: Times each clip repeats before advancing (default 3).

        Example::

            await d.show_playlist(["fire.gif", "wave.gif", "stars.gif"])
        """
        resolved: list[bytes | list[Image.Image]] = []
        for clip in clips:
            if isinstance(clip, (str, Path)):
                with open(clip, "rb") as f:
                    resolved.append(f.read())
            else:
                resolved.append(clip)  # type: ignore[arg-type]

        gif_bytes = make_playlist_gif(
            resolved,
            fps=fps,
            loops_per_clip=loops_per_clip,
            correction=self.correction,
        )
        logger.info(
            "Built playlist GIF: %d clip(s), %d loops each, %d bytes total",
            len(clips),
            loops_per_clip,
            len(gif_bytes),
        )
        await self._upload_gif(gif_bytes)

    async def _upload_gif(self, gif_bytes: bytes) -> None:
        """Internal: upload pre-encoded GIF bytes to device."""
        chunks = build_gif_chunks(gif_bytes)
        self._last_gif_bytes = gif_bytes
        self._last_action = "gif"

        logger.info("Uploading GIF (%d bytes, %d chunk(s))...", len(gif_bytes), len(chunks))
        await self._transport.write(commands.enter_image_mode())
        await asyncio.sleep(_PNG_WRITE_DELAY)

        for i, chunk_pkt in enumerate(chunks):
            logger.debug("GIF chunk %d/%d (%dB)", i + 1, len(chunks), len(chunk_pkt))
            # GIF chunks can exceed MAX_WRITE_SIZE — use write_stream (no-response slices)
            # then wait for the device ACK which arrives after it processes the full chunk
            await self._transport.write_stream(chunk_pkt)
            try:
                ack = await self._transport.wait_ack()
                logger.debug("Chunk %d ACK: %s", i + 1, ack.hex())
            except TimeoutError:
                logger.warning("No ACK for GIF chunk %d — continuing", i + 1)

        logger.info("GIF upload complete — device looping animation")

    # -- persistence / restore --------------------------------------------

    async def restore(self) -> None:
        """Re-send the last shown content (image/GIF/clock).

        The device does NOT persist custom GIFs or images across power loss.
        Call this after reconnecting to restore the previous display state.

        Note: clock and color modes do NOT need restore — device firmware
        reverts to its own default on power loss regardless.
        """
        if self._last_action == "gif" and self._last_gif_bytes:
            logger.info("Restoring last GIF...")
            await self._upload_gif(self._last_gif_bytes)
        elif self._last_action == "image" and self._last_image_png:
            logger.info("Restoring last image...")
            await self._send_image_payload(build_image_payload(self._last_image_png))
        elif self._last_action == "clock":
            logger.info("Restoring clock...")
            await self.show_clock()
        else:
            logger.warning("Nothing to restore (no prior show_* call recorded)")

    # -- raw pixel --------------------------------------------------------

    async def set_pixel(self, x: int, y: int, r: int, g: int, b: int, a: int = 0xFF) -> None:
        """Draw a single pixel."""
        await self._transport.write(commands.set_pixel(x, y, r, g, b, a))

    async def clear_canvas(self, r: int = 0, g: int = 0, b: int = 0) -> None:
        """Fill canvas with solid colour."""
        await self._transport.write(commands.clear_canvas(r, g, b))

    # -- persistent memory / slots -------------------------------------------

    async def save_gif_to_rotation(
        self,
        source: str | Path | bytes,
        slot: int,
        *,
        fps: float | None = None,
        loops: int = 3,
    ) -> None:
        """Save a GIF to persistent internal flash memory.

        Content survives power-off. Multiple calls with different `slot` values
        append GIFs to the rotation — the device cycles through them on button press.

        Confirmed working path on IDM-2E1463:

          1. send `05 00 04 01 01` (mode=1)
          2. send GIF chunks with slot_index byte = (slot - 1) in header tail
          3. wait final chunk ACK `05 00 01 00 03`
          4. send `05 00 04 01 00` (mode=0)

        The slot_index (last byte of 9-byte chunk header) is what the device uses
        to separate GIFs in the rotation. Sending the same slot_index twice
        overwrites. Incrementing it appends.

        Args:
            source: GIF file path, or raw GIF bytes already in memory.
            slot: 1-based slot number (1–100). Each unique slot number is a
                separate entry in the device rotation. Save slot=1, then slot=2,
                then slot=3 to build a 3-GIF rotation.
            fps: Override frame rate (file-based input only).
            loops: Times GIF loops before device advances (if in program mode). Default 3.

        Raises:
            ValueError: If slot outside valid range.
        """
        if not SLOT_PRG_MIN <= slot <= SLOT_PRG_MAX:
            raise ValueError(f"Slot must be {SLOT_PRG_MIN}–{SLOT_PRG_MAX}, got {slot}")

        if isinstance(source, (str, Path)):
            gif_bytes = load_gif(source, fps=fps, correction=self.correction, loops=loops)
        else:
            gif_bytes = source

        slot_index = slot - 1  # 0-based index for device header byte
        chunks = build_persistent_gif_chunks(gif_bytes, slot_index=slot_index)
        logger.info(
            "Saving GIF to persistent memory (%d bytes, %d loops, slot=%d, slot_index=0x%02x)...",
            len(gif_bytes),
            loops,
            slot,
            slot_index,
        )

        await self._transport.write(commands.enter_image_mode())
        await asyncio.sleep(_PNG_WRITE_DELAY)

        for i, chunk_pkt in enumerate(chunks):
            logger.debug("Persistent GIF chunk %d/%d (%dB)", i + 1, len(chunks), len(chunk_pkt))
            await self._transport.write_stream(chunk_pkt)
            try:
                ack = await self._transport.wait_ack(timeout=10.0)
                logger.debug("Persistent chunk %d ACK: %s", i + 1, ack.hex())
            except TimeoutError:
                logger.warning("No ACK for persistent GIF chunk %d — continuing", i + 1)

        await self._transport.write(commands.exit_image_mode())
        try:
            ack = await self._transport.wait_ack(timeout=2.0)
            logger.debug("Post-save mode ACK: %s", ack.hex())
        except TimeoutError:
            logger.warning("No post-save mode ACK — persistence may still have succeeded")

    async def memory_show(self, slot: int) -> None:
        """Switch display to show a previously-saved GIF from memory.

        Instantly displays content already stored in the slot — no data transfer.
        Content persists until device is powered off or another slot is selected.

        Args:
            slot: Slot number (1–9).
        """
        await self._transport.write(commands.select_screen(slot))
        self._last_action = f"memory_slot_{slot}"

    async def memory_clear(self, slot: int) -> None:
        """Erase content from a specific memory slot.

        Args:
            slot: Slot number to erase.

        Note:
            Protocol for erasing individual slots is not confirmed on iDotMatrix.
            This uses erase_data() which may require all populated slots to be
            specified. See doc/decisions/ADR-003-persistent-gif-storage.md.
        """
        await self._transport.write(commands.erase_data([slot]))

    async def memory_clear_all(self) -> None:
        """Erase content from ALL memory slots.

        Note:
            Protocol for erasing all slots is not confirmed on iDotMatrix.
            This sends an empty slot list to erase_data(). See ADR-003.
        """
        await self._transport.write(commands.erase_data([]))


    # -- slot queries (confirmed working) ---------------------------------

    async def count_slots(self) -> int:
        """Count persistent GIF slots stored on the device.

        Probes slots 1–9 using select_screen commands. Each slot that ACKs
        with success (last byte == 0x01) counts as populated. Stops at first
        empty slot.

        Confirmed live: IDM-2E1463 returns 3 after app-loaded GIFs.

        Returns:
            Number of populated slots (0–9).
        """
        count = 0
        for slot in range(1, 10):
            ack = await self._transport.probe_write_ack(
                commands.select_screen(slot), timeout=0.3
            )
            if ack is not None and len(ack) > 0 and ack[-1] == 0x01:
                count += 1
            else:
                break  # first empty slot = done
        return count

    async def list_slots(self) -> list[int]:
        """Return list of populated slot numbers (1-based).

        Example: [1, 2, 3] means slots 1, 2, 3 have content.
        """
        n = await self.count_slots()
        return list(range(1, n + 1))
