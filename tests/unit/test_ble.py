"""
Unit tests for hal/ble.py — pure functions and validation, no hardware.
"""

from __future__ import annotations

import pytest

from dmd.hal.ble import (
    MAX_WRITE_SIZE,
    ACK_TIMEOUT,
    CONNECT_TIMEOUT,
    RECONNECT_RETRIES,
    SERVICE_UUID,
    WRITE_UUID,
    NOTIFY_UUID,
    AE_SERVICE_UUID,
    AE_WRITE_UUID,
    AE_NOTIFY_UUID,
    _mac_to_dbus_path,
    BLEDisplay,
)


class TestConstants:
    def test_max_write_size(self) -> None:
        assert MAX_WRITE_SIZE == 512

    def test_ack_timeout(self) -> None:
        assert ACK_TIMEOUT == 5.0

    def test_connect_timeout(self) -> None:
        assert CONNECT_TIMEOUT == 15.0

    def test_reconnect_retries(self) -> None:
        assert RECONNECT_RETRIES == 3

    def test_service_uuid(self) -> None:
        assert SERVICE_UUID == "000000fa-0000-1000-8000-00805f9b34fb"

    def test_write_uuid(self) -> None:
        assert WRITE_UUID == "0000fa02-0000-1000-8000-00805f9b34fb"

    def test_notify_uuid(self) -> None:
        assert NOTIFY_UUID == "0000fa03-0000-1000-8000-00805f9b34fb"

    def test_ae_service_uuid(self) -> None:
        assert AE_SERVICE_UUID == "0000ae00-0000-1000-8000-00805f9b34fb"

    def test_ae_write_uuid(self) -> None:
        assert AE_WRITE_UUID == "0000ae01-0000-1000-8000-00805f9b34fb"

    def test_ae_notify_uuid(self) -> None:
        assert AE_NOTIFY_UUID == "0000ae02-0000-1000-8000-00805f9b34fb"


class TestMacToDbusPath:
    def test_basic(self) -> None:
        path = _mac_to_dbus_path("AA:BB:CC:DD:EE:FF")
        assert path == "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF"

    def test_lowercase_converted(self) -> None:
        path = _mac_to_dbus_path("aa:bb:cc:dd:ee:ff")
        assert path == "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF"

    def test_custom_adapter(self) -> None:
        path = _mac_to_dbus_path("AA:BB:CC:DD:EE:FF", adapter="hci1")
        assert path == "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF"


class TestBLEDisplayConstructor:
    def test_stores_mac(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        assert d.mac == "AA:BB:CC:DD:EE:FF"

    def test_default_max_write_size(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        assert d.max_write_size == MAX_WRITE_SIZE

    def test_custom_max_write_size(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF", max_write_size=256)
        assert d.max_write_size == 256

    def test_initially_not_connected(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        assert d.is_connected is False

    def test_initial_ack_event_clear(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        assert not d._ack_event.is_set()

    def test_initial_last_notify_none(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        assert d._last_notify is None


class TestBLEDisplayOnNotify:
    def test_stores_data(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        data = bytearray(b"\x05\x00\x01\x00\x03")
        d._on_notify(0, data)
        assert d._last_notify == data

    def test_sets_ack_event(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        d._on_notify(0, bytearray(b"\x01"))
        assert d._ack_event.is_set()

    def test_multiple_notifications(self) -> None:
        d = BLEDisplay("AA:BB:CC:DD:EE:FF")
        d._on_notify(0, bytearray(b"\x01"))
        d._on_notify(0, bytearray(b"\x02"))
        assert d._last_notify == bytearray(b"\x02")
