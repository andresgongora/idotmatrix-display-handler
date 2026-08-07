"""
hal/ble.py — BLE transport for IDM LED pixel display.

Handles connection, writes, and notifications only.
No protocol logic lives here — see dmd.protocol.*.

BLE UUIDs (confirmed live on IDM-2E1463):
  Service:  000000fa-0000-1000-8000-00805f9b34fb
  Write:    0000fa02-0000-1000-8000-00805f9b34fb
  Notify:   0000fa03-0000-1000-8000-00805f9b34fb

BlueZ / bleak v3 note:
  Connecting by MAC alone fails if the device is not in the bleak scan
  cache.  _make_ble_device() checks the BlueZ D-Bus manager first (fast
  path when device is already connected), then falls back to a BLE scan.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from bleak import BleakClient, BleakScanner, BLEDevice
from bleak.exc import BleakError

logger = logging.getLogger(__name__)

# BLE UUIDs — confirmed live
SERVICE_UUID = "000000fa-0000-1000-8000-00805f9b34fb"
WRITE_UUID   = "0000fa02-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID  = "0000fa03-0000-1000-8000-00805f9b34fb"

# Secondary service — content management / "now playing" notifications
# Write-without-response only; notify on button press and [0x00] query.
AE_SERVICE_UUID = "0000ae00-0000-1000-8000-00805f9b34fb"
AE_WRITE_UUID   = "0000ae01-0000-1000-8000-00805f9b34fb"
AE_NOTIFY_UUID  = "0000ae02-0000-1000-8000-00805f9b34fb"

# Defaults
MAX_WRITE_SIZE   = 512    # bytes per write-without-response (MTU 517 observed)
CONNECT_TIMEOUT  = 15.0   # seconds
ACK_TIMEOUT      = 5.0    # seconds
RECONNECT_RETRIES = 3


# ---------------------------------------------------------------------------
# BlueZ / bleak connection helpers
# ---------------------------------------------------------------------------

def _mac_to_dbus_path(mac: str, adapter: str = "hci0") -> str:
    safe = mac.upper().replace(":", "_")
    return f"/org/bluez/{adapter}/dev_{safe}"


async def _make_ble_device(mac: str, scan_timeout: float = 10.0) -> BLEDevice:
    """Resolve MAC → BLEDevice for bleak v3 on Linux.

    1. Check BlueZ D-Bus manager (instant if already connected).
    2. Scan for device if not cached.
    3. Fallback — bleak gives a meaningful error.
    """
    try:
        from bleak.backends.bluezdbus.manager import get_global_bluez_manager
        mgr = await get_global_bluez_manager()
        path = _mac_to_dbus_path(mac)
        device1 = mgr._properties.get(path, {}).get("org.bluez.Device1", {})
        if device1:
            name = device1.get("Name", mac)
            logger.debug("BlueZ cache hit: %s at %s", name, path)
            return BLEDevice(mac, name, {"path": path})
    except Exception as exc:  # noqa: BLE001
        logger.debug("BlueZ cache miss: %s", exc)

    logger.info("Scanning for %s (%.0fs)...", mac, scan_timeout)
    device = await BleakScanner.find_device_by_address(mac, timeout=scan_timeout)
    if device is not None:
        return device

    logger.warning("Device %s not found; attempting connect anyway", mac)
    return BLEDevice(mac, mac, {})


# ---------------------------------------------------------------------------
# BLEDisplay — raw transport
# ---------------------------------------------------------------------------

class BLEDisplay:
    """Async BLE transport for the IDM LED display.

    Provides raw write/notify access. Use dmd.Display for the
    high-level API (image upload, GIF upload, brightness, etc.).

    Usage::

        async with BLEDisplay("<your-mac>") as t:
            await t.write(some_bytes)
            ack = await t.wait_ack()
    """

    def __init__(self, mac: str, *, max_write_size: int = MAX_WRITE_SIZE) -> None:
        self.mac = mac
        self.max_write_size = max_write_size
        self._client: BleakClient | None = None
        self._ack_event = asyncio.Event()
        self._last_notify: bytearray | None = None

    # -- context manager --------------------------------------------------

    async def __aenter__(self) -> "BLEDisplay":
        await self.connect()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.disconnect()

    # -- connection -------------------------------------------------------

    async def connect(self, retries: int = RECONNECT_RETRIES) -> None:
        """Connect with retry. Handles BlueZ cache and scan fallback."""
        for attempt in range(1, retries + 1):
            client: BleakClient | None = None
            try:
                logger.info("Connecting to %s (attempt %d/%d)", self.mac, attempt, retries)
                dev = await _make_ble_device(self.mac)
                client = BleakClient(dev, timeout=CONNECT_TIMEOUT)
                await client.connect()  # type: ignore[union-attr]
                await client.start_notify(NOTIFY_UUID, self._on_notify)  # type: ignore[union-attr]
                self._client = client
                logger.info("Connected to %s", self.mac)
                return
            except (BleakError, asyncio.TimeoutError) as exc:
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:  # noqa: BLE001
                        pass
                logger.warning("Connect attempt %d failed: %s", attempt, exc)
                if attempt == retries:
                    raise
                await asyncio.sleep(1.0 * attempt)

    async def disconnect(self) -> None:
        """Disconnect cleanly."""
        if self._client and self._client.is_connected:
            try:
                await self._client.stop_notify(NOTIFY_UUID)
            except BleakError:
                pass
            await self._client.disconnect()
            logger.info("Disconnected from %s", self.mac)
        self._client = None

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    # -- notify -----------------------------------------------------------

    def _on_notify(self, _handle: int, data: bytearray) -> None:
        logger.debug("Notify: %s", data.hex())
        self._last_notify = data
        self._ack_event.set()

    async def wait_ack(self, timeout: float = ACK_TIMEOUT) -> bytearray:
        """Block until a BLE notification arrives, return its bytes."""
        self._ack_event.clear()
        try:
            await asyncio.wait_for(self._ack_event.wait(), timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"No ACK within {timeout}s") from exc
        return self._last_notify  # type: ignore[return-value]

    # -- writes -----------------------------------------------------------

    async def write(self, data: bytes, *, response: bool = False) -> None:
        """Single BLE write (≤max_write_size bytes, default without-response)."""
        if not self.is_connected:
            raise RuntimeError("Not connected")
        if len(data) > self.max_write_size:
            raise ValueError(
                f"Payload {len(data)}B > max {self.max_write_size}B. "
                "Split manually or increase max_write_size."
            )
        logger.debug("Write(%s) %dB", "resp" if response else "no-resp", len(data))
        await self._client.write_gatt_char(WRITE_UUID, data, response=response)  # type: ignore[union-attr]

    async def write_stream(self, data: bytes) -> None:
        """Write a large byte stream in max_write_size slices (no response, no ACK wait).

        Used for static PNG payload where the BLE layer handles fragmentation
        and the device ACKs once at the end.
        """
        for i in range(0, len(data), self.max_write_size):
            await self.write(data[i : i + self.max_write_size])

    async def write_with_response(self, data: bytes, timeout: float = ACK_TIMEOUT) -> bytearray:
        """Write a large payload in max_write_size slices (with response), then wait for ACK.

        Used for slot-based uploads (0x0003 GIF save) where the device ACKs
        the entire transfer once complete.

        Args:
            data: Full payload (may exceed max_write_size — split internally).
            timeout: How long to wait for the final ACK notification.

        Returns:
            The ACK notification bytes.
        """
        self._ack_event.clear()
        for i in range(0, len(data), self.max_write_size):
            chunk = data[i : i + self.max_write_size]
            logger.debug("write_with_response chunk %dB", len(chunk))
            await self._client.write_gatt_char(WRITE_UUID, chunk, response=True)  # type: ignore[union-attr]
        try:
            await asyncio.wait_for(self._ack_event.wait(), timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"No ACK within {timeout}s") from exc
        return self._last_notify  # type: ignore[return-value]

    # -- low-level probe (no protocol knowledge) --------------------------

    async def probe_write_ack(
        self,
        cmd: bytes,
        *,
        timeout: float = 0.3,
    ) -> bytearray | None:
        """Write a single command without response and return the ACK notification.

        Generic primitive for polling/probing. Caller supplies fully-built
        command bytes (no packet construction here).

        Args:
            cmd: Fully framed command bytes.
            timeout: Seconds to wait for ACK notification. Returns None on timeout.

        Returns:
            Notification bytes if ACK arrived within timeout, else None.
        """
        if not self.is_connected:
            raise RuntimeError("Not connected")
        self._ack_event.clear()
        await self._client.write_gatt_char(WRITE_UUID, cmd, response=False)  # type: ignore[union-attr]
        try:
            await asyncio.wait_for(self._ack_event.wait(), timeout)
            return self._last_notify
        except asyncio.TimeoutError:
            return None

    # -- scan (no connection needed) --------------------------------------

    @classmethod
    async def scan(
        cls,
        timeout: float = 10.0,
        *,
        name_prefix: str = "IDM",
        callback: Callable[[str, str], None] | None = None,
    ) -> list[tuple[str, str]]:
        """Scan for IDM devices. Returns [(mac, name), ...]."""
        found: list[tuple[str, str]] = []

        def _detect(device: object, _adv: object) -> None:
            name = getattr(device, "name", "") or ""
            addr = getattr(device, "address", "")
            if name.startswith(name_prefix):
                found.append((addr, name))
                if callback:
                    callback(addr, name)

        await BleakScanner.discover(timeout=timeout, detection_callback=_detect)
        return found
