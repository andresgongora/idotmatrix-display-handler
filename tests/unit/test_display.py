"""
Unit tests for display.py — mocked BLE transport, no hardware.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

from dmd.display import Display
from dmd.protocol.color import ColorCorrection


@pytest.fixture
def mock_ble():
    with patch("dmd.display.BLEDisplay") as mock_cls:
        instance = AsyncMock()
        instance.connect = AsyncMock()
        instance.disconnect = AsyncMock()
        instance.write = AsyncMock()
        instance.write_stream = AsyncMock()
        instance.wait_ack = AsyncMock(return_value=bytearray(b"\x05\x00\x01\x00\x03"))
        instance.probe_write_ack = AsyncMock(return_value=bytearray(b"\x01"))
        instance.is_connected = True
        mock_cls.return_value = instance
        yield instance


class TestDisplayConstructor:
    def test_default_correction_is_calibrated(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        assert d.correction is not None
        assert d.correction._r_lut[128] != 128

    def test_explicit_neutral_correction(self, mock_ble) -> None:
        cc = ColorCorrection.neutral()
        d = Display("AA:BB:CC:DD:EE:FF", correction=cc)
        assert d.correction is cc
        assert d.correction._r_lut[128] == 128

    def test_explicit_custom_correction(self, mock_ble) -> None:
        cc = ColorCorrection(gamma=2.0)
        d = Display("AA:BB:CC:DD:EE:FF", correction=cc)
        assert d.correction is cc


class TestDisplayContextManager:
    async def test_aenter_connects(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        await d.__aenter__()
        mock_ble.connect.assert_awaited_once()

    async def test_aexit_disconnects(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        await d.__aenter__()
        await d.__aexit__(None, None, None)
        mock_ble.disconnect.assert_awaited_once()

    async def test_connect_method(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        await d.connect()
        mock_ble.connect.assert_awaited_once()

    async def test_disconnect_method(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        await d.disconnect()
        mock_ble.disconnect.assert_awaited_once()

    async def test_is_connected_delegates(self, mock_ble) -> None:
        d = Display("AA:BB:CC:DD:EE:FF")
        mock_ble.is_connected = True
        assert d.is_connected is True
        mock_ble.is_connected = False
        assert d.is_connected is False


class TestDisplayPowerCommands:
    async def test_power_on(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.power_on()
        mock_ble.write.assert_awaited()
        args = mock_ble.write.call_args_list[0][0][0]
        assert args[-1] == 0x01

    async def test_power_off(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.power_off()
        args = mock_ble.write.call_args_list[0][0][0]
        assert args[-1] == 0x00

    async def test_set_brightness(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.set_brightness(50)
        args = mock_ble.write.call_args_list[0][0][0]
        assert args[-1] == 50

    async def test_flip_screen(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.flip_screen(True)
        args = mock_ble.write.call_args_list[0][0][0]
        assert args[-1] == 0x01

    async def test_freeze_screen(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.freeze_screen()
        mock_ble.write.assert_awaited()

    async def test_soft_reset_sends_two_packets(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.soft_reset()
        assert mock_ble.write.await_count == 2

    async def test_factory_reset(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.factory_reset()
        mock_ble.write.assert_awaited()


class TestDisplayClock:
    async def test_show_clock(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_clock()
        mock_ble.write.assert_awaited()
        assert d._last_action == "clock"

    async def test_show_clock_with_params(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_clock(style=3, show_date=False, hour24=False, r=100, g=200, b=50)
        mock_ble.write.assert_awaited()

    async def test_sync_time(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.sync_time()
        mock_ble.write.assert_awaited()


class TestDisplayFullscreenColor:
    async def test_show_fullscreen_color(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_fullscreen_color(255, 128, 0)
        mock_ble.write.assert_awaited()
        assert d._last_action == "color"


class TestDisplayImage:
    async def test_show_image_from_path(self, mock_ble, tmp_path) -> None:
        img = Image.new("RGB", (32, 32), (255, 0, 0))
        p = tmp_path / "test.png"
        img.save(p)
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_image(p)
        assert d._last_action == "image"
        assert d._last_image_png is not None
        mock_ble.write.assert_awaited()
        mock_ble.write_stream.assert_awaited()

    async def test_show_image_from_pil(self, mock_ble) -> None:
        img = Image.new("RGB", (32, 32), (0, 255, 0))
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_image(img)
        assert d._last_action == "image"

    async def test_show_image_applies_correction(self, mock_ble) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGB", (32, 32), (128, 128, 128))
        async with Display("AA:BB:CC:DD:EE:FF", correction=cc) as d:
            await d.show_image(img)
        assert d._last_image_png is not None

    async def test_show_image_ack_timeout_continues(self, mock_ble) -> None:
        mock_ble.wait_ack = AsyncMock(side_effect=TimeoutError("no ACK"))
        img = Image.new("RGB", (32, 32), (255, 0, 0))
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_image(img)
        assert d._last_action == "image"


class TestDisplayGif:
    async def test_show_gif_bytes(self, mock_ble) -> None:
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_gif_bytes(gif)
        assert d._last_action == "gif"
        assert d._last_gif_bytes == gif

    async def test_show_gif_now(self, mock_ble, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(self._make_gif_bytes())
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_gif_now(p)
        assert d._last_action == "gif"

    async def test_show_frames(self, mock_ble) -> None:
        frames = [Image.new("RGBA", (32, 32), (i * 80, 0, 0, 255)) for i in range(3)]
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_frames(frames, fps=10.0)
        assert d._last_action == "gif"

    async def test_show_playlist(self, mock_ble, tmp_path) -> None:
        p = tmp_path / "clip.gif"
        p.write_bytes(self._make_gif_bytes())
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_playlist([p], loops_per_clip=2)
        assert d._last_action == "gif"

    async def test_show_playlist_with_bytes_clip(self, mock_ble) -> None:
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_playlist([gif], loops_per_clip=1)
        assert d._last_action == "gif"

    async def test_show_playlist_with_frame_list_clip(self, mock_ble) -> None:
        frames = [Image.new("RGBA", (32, 32), (0, i * 80, 0, 255)) for i in range(2)]
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_playlist([frames], fps=5.0, loops_per_clip=1)
        assert d._last_action == "gif"

    async def test_show_gif_ack_timeout_continues(self, mock_ble) -> None:
        mock_ble.wait_ack = AsyncMock(side_effect=TimeoutError("no ACK"))
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.show_gif_bytes(gif)
        assert d._last_action == "gif"

    def _make_gif_bytes(self, n: int = 3) -> bytes:
        frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(n)]
        buf = __import__("io").BytesIO()
        frames[0].save(
            buf, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100] * n, disposal=2,
        )
        return buf.getvalue()


class TestDisplayRestore:
    async def test_restore_gif(self, mock_ble) -> None:
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            d._last_action = "gif"
            d._last_gif_bytes = gif
            await d.restore()
        assert mock_ble.write_stream.await_count >= 1

    async def test_restore_image(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            d._last_action = "image"
            d._last_image_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50
            await d.restore()
        mock_ble.write_stream.assert_awaited()

    async def test_restore_clock(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            d._last_action = "clock"
            await d.restore()
        mock_ble.write.assert_awaited()

    async def test_restore_nothing(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            d._last_action = None
            await d.restore()

    def _make_gif_bytes(self, n: int = 3) -> bytes:
        frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(n)]
        buf = __import__("io").BytesIO()
        frames[0].save(
            buf, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100] * n, disposal=2,
        )
        return buf.getvalue()


class TestDisplayPixel:
    async def test_set_pixel(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.set_pixel(5, 10, 255, 0, 0)
        mock_ble.write.assert_awaited()

    async def test_clear_canvas(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.clear_canvas(0, 0, 0)
        mock_ble.write.assert_awaited()


class TestDisplayMemory:
    async def test_save_gif_to_rotation_invalid_slot(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            with pytest.raises(ValueError):
                await d.save_gif_to_rotation(b"GIF89a", slot=0)

    async def test_save_gif_to_rotation_invalid_slot_high(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            with pytest.raises(ValueError):
                await d.save_gif_to_rotation(b"GIF89a", slot=101)

    async def test_save_gif_to_rotation_bytes(self, mock_ble) -> None:
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.save_gif_to_rotation(gif, slot=1)
        mock_ble.write_stream.assert_awaited()

    async def test_save_gif_to_rotation_ack_timeout(self, mock_ble) -> None:
        mock_ble.wait_ack = AsyncMock(side_effect=TimeoutError("no ACK"))
        gif = self._make_gif_bytes()
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.save_gif_to_rotation(gif, slot=1)

    async def test_save_gif_to_rotation_from_path(self, mock_ble, tmp_path) -> None:
        p = tmp_path / "anim.gif"
        p.write_bytes(self._make_gif_bytes())
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.save_gif_to_rotation(p, slot=1)
        mock_ble.write_stream.assert_awaited()

    async def test_memory_show(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.memory_show(slot=3)
        mock_ble.write.assert_awaited()
        assert d._last_action == "memory_slot_3"

    async def test_memory_clear(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.memory_clear(slot=1)
        mock_ble.write.assert_awaited()

    async def test_memory_clear_all(self, mock_ble) -> None:
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            await d.memory_clear_all()
        mock_ble.write.assert_awaited()

    async def test_count_slots(self, mock_ble) -> None:
        mock_ble.probe_write_ack = AsyncMock(return_value=bytearray(b"\x01"))
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            count = await d.count_slots()
        assert count == 9

    async def test_count_slots_empty(self, mock_ble) -> None:
        mock_ble.probe_write_ack = AsyncMock(return_value=None)
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            count = await d.count_slots()
        assert count == 0

    async def test_list_slots(self, mock_ble) -> None:
        mock_ble.probe_write_ack = AsyncMock(return_value=bytearray(b"\x01"))
        async with Display("AA:BB:CC:DD:EE:FF") as d:
            slots = await d.list_slots()
        assert slots == [1, 2, 3, 4, 5, 6, 7, 8, 9]

    def _make_gif_bytes(self, n: int = 3) -> bytes:
        frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(n)]
        buf = __import__("io").BytesIO()
        frames[0].save(
            buf, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100] * n, disposal=2,
        )
        return buf.getvalue()
