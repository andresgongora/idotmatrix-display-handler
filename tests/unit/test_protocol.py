"""
Unit tests for protocol/framing.py and protocol/commands.py — pure logic, no hardware.
"""

import struct
from datetime import datetime

import pytest

from dmd.protocol.framing import packet
from dmd.protocol.commands import (
    clear_canvas,
    enter_image_mode,
    erase_data,
    exit_image_mode,
    factory_reset_device,
    flip_screen,
    freeze_screen,
    power_off,
    power_on,
    program_mode,
    select_screen,
    set_brightness,
    set_pixel,
    soft_reset_device,
    set_time,
    show_clock,
    show_fullscreen_color,
)


class TestPacketFraming:
    def test_length_includes_header(self) -> None:
        pkt = packet(0x0001, b"\xAA\xBB")
        length = struct.unpack_from("<H", pkt, 0)[0]
        assert length == 6  # 2 len + 2 cmd + 2 payload

    def test_length_no_payload(self) -> None:
        pkt = packet(0x0001)
        assert struct.unpack_from("<H", pkt, 0)[0] == 4

    def test_cmd_little_endian(self) -> None:
        pkt = packet(0xABCD)
        assert struct.unpack_from("<H", pkt, 2)[0] == 0xABCD

    def test_payload_appended(self) -> None:
        payload = b"\x01\x02\x03"
        pkt = packet(0x0001, payload)
        assert pkt[4:] == payload


class TestPowerCommands:
    def test_power_on(self) -> None:
        assert power_on()[-1] == 0x01

    def test_power_off(self) -> None:
        assert power_off()[-1] == 0x00

    def test_power_on_length(self) -> None:
        assert len(power_on()) == 5

    def test_freeze_screen_length(self) -> None:
        assert len(freeze_screen()) == 4  # no payload

    def test_flip_screen_on(self) -> None:
        assert flip_screen(True)[-1] == 0x01

    def test_flip_screen_off(self) -> None:
        assert flip_screen(False)[-1] == 0x00

    def test_soft_reset_returns_two_packets(self) -> None:
        p1, p2 = soft_reset_device()
        assert p1 == bytes.fromhex("04000380")
        assert p2 == bytes.fromhex("0500048050")

    def test_factory_reset_packet(self) -> None:
        assert factory_reset_device() == bytes.fromhex("110002010c000102030405060708090a0b")


class TestBrightness:
    @pytest.mark.parametrize("level", [0, 1, 50, 99, 100])
    def test_valid(self, level: int) -> None:
        assert set_brightness(level)[-1] == level

    @pytest.mark.parametrize("bad", [-1, 101, 255])
    def test_invalid(self, bad: int) -> None:
        with pytest.raises(ValueError):
            set_brightness(bad)


class TestSetTime:
    def test_set_time_length(self) -> None:
        pkt = set_time(datetime(2024, 6, 14, 12, 30, 0))
        # 4 header + 7 payload = 11
        assert len(pkt) == 11

    def test_set_time_year(self) -> None:
        pkt = set_time(datetime(2024, 6, 14, 12, 30, 0))
        assert pkt[4] == 24   # year % 100

    def test_set_time_month(self) -> None:
        pkt = set_time(datetime(2024, 6, 14, 12, 30, 0))
        assert pkt[5] == 6

    def test_set_time_hour(self) -> None:
        pkt = set_time(datetime(2024, 6, 14, 12, 30, 0))
        assert pkt[8] == 12


class TestClockCommand:
    def test_show_clock_opcode(self) -> None:
        pkt = show_clock()
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x0106

    def test_show_clock_default_flags(self) -> None:
        pkt = show_clock(style=0, show_date=True, hour24=True)
        flags = pkt[4]
        assert flags & 0x80  # show_date bit
        assert flags & 0x40  # hour24 bit

    def test_show_clock_invalid_style(self) -> None:
        with pytest.raises(ValueError):
            show_clock(style=8)

    def test_show_clock_rgb(self) -> None:
        pkt = show_clock(r=255, g=0, b=128)
        assert pkt[5] == 255
        assert pkt[6] == 0
        assert pkt[7] == 128


class TestFullscreenColor:
    def test_fullscreen_color_opcode(self) -> None:
        pkt = show_fullscreen_color(255, 0, 0)
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x0202

    def test_fullscreen_color_rgb(self) -> None:
        pkt = show_fullscreen_color(10, 20, 30)
        assert pkt[4] == 10
        assert pkt[5] == 20
        assert pkt[6] == 30


class TestModeCommands:
    def test_enter_image_mode_opcode(self) -> None:
        pkt = enter_image_mode()
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x0104
        assert pkt[-1] == 0x01

    def test_exit_image_mode(self) -> None:
        assert exit_image_mode()[-1] == 0x00


class TestSetPixel:
    def test_payload_order(self) -> None:
        pkt = set_pixel(5, 10, 255, 128, 0)
        r, g, b, a, x, y = pkt[4:]
        assert (r, g, b, a, x, y) == (255, 128, 0, 0xFF, 5, 10)

    def test_custom_alpha(self) -> None:
        pkt = set_pixel(0, 0, 100, 100, 100, a=200)
        assert pkt[7] == 200


class TestSlotCommands:
    def test_select_screen_opcode(self) -> None:
        pkt = select_screen(1)
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x8007

    def test_select_screen_slot_byte(self) -> None:
        for slot in [1, 3, 9]:
            pkt = select_screen(slot)
            assert pkt[-1] == slot

    def test_erase_data_all_opcode(self) -> None:
        pkt = erase_data([])
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x0102

    def test_erase_data_all_payload(self) -> None:
        pkt = erase_data([])
        # all-erase: payload bytes = [0x00, 0x00]
        assert pkt[4] == 0x00 and pkt[5] == 0x00

    def test_erase_data_specific_slots(self) -> None:
        pkt = erase_data([1, 2])
        assert len(pkt) > 6  # has slot bytes

    def test_program_mode_opcode(self) -> None:
        pkt = program_mode([1])
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x8008

    def test_program_mode_includes_slot(self) -> None:
        pkt = program_mode([3])
        assert 3 in pkt[4:]

    def test_program_mode_multiple_slots(self) -> None:
        pkt = program_mode([1, 2, 3])
        for slot in [1, 2, 3]:
            assert slot in pkt[4:]
