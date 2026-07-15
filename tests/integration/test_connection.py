"""
Integration tests — require live BLE device.

Run with: uv run pytest tests/integration/ --mac <your-mac>
"""

import asyncio
from pathlib import Path

import pytest

from dmd import Display
from dmd.hal.ble import BLEDisplay, NOTIFY_UUID, SERVICE_UUID, WRITE_UUID
from dmd.protocol.commands import power_on, set_brightness


@pytest.mark.integration
@pytest.mark.asyncio
async def test_connect_disconnect(device_mac: str) -> None:
    """Verify connect/disconnect cycle."""
    t = BLEDisplay(device_mac)
    await t.connect()
    assert t.is_connected
    await t.disconnect()
    assert not t.is_connected


@pytest.mark.integration
@pytest.mark.asyncio
async def test_services_present(device_mac: str) -> None:
    """Verify expected BLE services and characteristics are present."""
    async with BLEDisplay(device_mac) as t:
        service_uuids = [s.uuid for s in t._client.services]
        assert SERVICE_UUID in service_uuids, f"Service missing; got {service_uuids}"
        for svc in t._client.services:
            if svc.uuid == SERVICE_UUID:
                char_uuids = [c.uuid for c in svc.characteristics]
                assert WRITE_UUID in char_uuids
                assert NOTIFY_UUID in char_uuids
                break


@pytest.mark.integration
@pytest.mark.asyncio
async def test_power_on(device_mac: str) -> None:
    async with BLEDisplay(device_mac) as t:
        await t.write(power_on())
        await asyncio.sleep(0.5)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_brightness(device_mac: str) -> None:
    async with BLEDisplay(device_mac) as t:
        for level in [10, 50, 100]:
            await t.write(set_brightness(level))
            await asyncio.sleep(0.3)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_display_api_brightness(device_mac: str) -> None:
    """High-level Display API: set brightness."""
    async with Display(device_mac) as d:
        await d.set_brightness(80)
        await asyncio.sleep(0.3)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_display_api_persistent_save(device_mac: str) -> None:
    """Replay confirmed persistent-save path through public API.

    This is intentionally weak on assertions because firmware-controlled bank
    routing is still unresolved. Main regression signal: save path completes
    without exception and slot probe still returns at least one populated bank.
    """
    gif_path = Path(__file__).resolve().parents[2] / "assets" / "doomguy_walk.gif"
    async with Display(device_mac) as d:
        await d.save_to_memory(gif_path, slot=1)
        await asyncio.sleep(0.5)
        slots = await d.memory_list()
    assert slots, "Expected at least one populated persistent slot after save"
