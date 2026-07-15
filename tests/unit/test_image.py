"""
Unit tests for protocol/image.py and protocol/gif.py — no hardware, no BLE.
"""

import struct
import zlib

import pytest
from PIL import Image

from dmd.protocol.image import (
    DISPLAY_HEIGHT,
    DISPLAY_WIDTH,
    build_image_payload,
    pil_to_png,
)
from dmd.protocol.gif import (
    build_gif_chunks,
    build_persistent_gif_chunks,
    build_slot_gif_packet,
    frames_to_gif,
)


# ---------------------------------------------------------------------------
# image.py
# ---------------------------------------------------------------------------

class TestPilToPng:
    def test_output_is_png(self) -> None:
        img = Image.new("RGB", (64, 64))
        png = pil_to_png(img)
        assert png[:8] == b"\x89PNG\r\n\x1a\n"

    def test_resize_to_display(self) -> None:
        # Large image → must encode at display resolution
        img = Image.new("RGBA", (512, 512), (200, 0, 0, 255))
        png = pil_to_png(img)
        decoded = Image.open(__import__("io").BytesIO(png))
        assert decoded.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)

    def test_converts_rgb_to_rgba(self) -> None:
        img = Image.new("RGB", (32, 32))
        png = pil_to_png(img)
        decoded = Image.open(__import__("io").BytesIO(png))
        assert decoded.mode == "RGBA"


class TestBuildImagePayload:
    def _fake(self, size: int) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_single_chunk_total_length(self) -> None:
        data = self._fake(100)
        payload = build_image_payload(data)
        idk = struct.unpack_from("<h", payload, 0)[0]
        assert idk == len(data) + 1  # 1 chunk

    def test_first_chunk_marker_bytes(self) -> None:
        payload = build_image_payload(self._fake(100))
        assert payload[2:4] == b"\x00\x00"
        assert payload[4] == 0x00  # first chunk flag

    def test_png_len_field(self) -> None:
        data = self._fake(100)
        payload = build_image_payload(data)
        assert struct.unpack_from("<I", payload, 5)[0] == 100

    def test_data_follows_9byte_header(self) -> None:
        data = self._fake(50)
        payload = build_image_payload(data)
        assert payload[9:] == data

    def test_multi_chunk_second_flag(self) -> None:
        data = self._fake(5000)  # 2 chunks: 4096 + 904
        payload = build_image_payload(data)
        second_start = 9 + 4096
        assert payload[second_start + 4] == 0x02

    def test_total_length_single_chunk(self) -> None:
        data = self._fake(100)
        assert len(build_image_payload(data)) == 9 + 100


# ---------------------------------------------------------------------------
# gif.py
# ---------------------------------------------------------------------------

class TestFramesToGif:
    def test_returns_gif_bytes(self) -> None:
        frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(3)]
        gif = frames_to_gif(frames, fps=10.0)
        assert gif[:6] == b"GIF89a"

    def test_accepts_any_size_frames(self) -> None:
        frames = [Image.new("RGB", (128, 128))]
        gif = frames_to_gif(frames)
        assert len(gif) > 0


class TestBuildGifChunks:
    _HEADER = 16

    def _fake(self, size: int) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_single_chunk(self) -> None:
        assert len(build_gif_chunks(self._fake(100))) == 1

    def test_multi_chunk(self) -> None:
        assert len(build_gif_chunks(self._fake(5000))) == 2

    def test_chunk_total_len(self) -> None:
        data = self._fake(100)
        pkt = build_gif_chunks(data)[0]
        assert struct.unpack_from("<H", pkt, 0)[0] == 100 + self._HEADER

    def test_type_marker(self) -> None:
        pkt = build_gif_chunks(self._fake(50))[0]
        assert pkt[2:4] == b"\x01\x00"

    def test_first_flag_zero(self) -> None:
        assert build_gif_chunks(self._fake(50))[0][4] == 0x00

    def test_second_flag_two(self) -> None:
        assert build_gif_chunks(self._fake(5000))[1][4] == 0x02

    def test_gif_len_field(self) -> None:
        data = self._fake(200)
        pkt = build_gif_chunks(data)[0]
        assert struct.unpack_from("<I", pkt, 5)[0] == 200

    def test_crc32_field(self) -> None:
        data = self._fake(200)
        pkt = build_gif_chunks(data)[0]
        expected = zlib.crc32(data) & 0xFFFFFFFF
        assert struct.unpack_from("<I", pkt, 9)[0] == expected

    def test_fixed_trailer(self) -> None:
        pkt = build_gif_chunks(self._fake(50))[0]
        assert pkt[13:16] == b"\x05\x00\x0d"

    def test_data_follows_header(self) -> None:
        data = self._fake(50)
        pkt = build_gif_chunks(data)[0]
        assert pkt[self._HEADER:] == data


class TestBuildPersistentGifChunks:
    _HEADER = 16

    def test_confirmed_tail_magic(self) -> None:
        # bytes 13-14 = 0x0500 (time sign), byte 15 = slot_index (0 by default)
        pkt = build_persistent_gif_chunks(b"abc")[0]
        assert pkt[13:15] == b"\x05\x00"
        assert pkt[15] == 0x00  # slot_index=0 default

    def test_slot_index_in_header(self) -> None:
        for slot_index in [0, 1, 2, 9, 0xFF]:
            pkt = build_persistent_gif_chunks(b"abc", slot_index=slot_index)[0]
            assert pkt[15] == slot_index

    def test_data_follows_header(self) -> None:
        data = b"abcdef"
        pkt = build_persistent_gif_chunks(data)[0]
        assert pkt[self._HEADER:] == data


class TestBuildSlotGifPacket:
    def _fake_gif(self, size: int = 200) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_opcode_0x0003(self) -> None:
        pkt = build_slot_gif_packet(self._fake_gif(), slot=1)
        assert struct.unpack_from("<H", pkt, 2)[0] == 0x0003

    def test_slot_byte_present(self) -> None:
        for slot in [1, 5, 100]:
            pkt = build_slot_gif_packet(self._fake_gif(), slot=slot)
            assert slot in pkt[4:]

    def test_gif_size_field(self) -> None:
        data = self._fake_gif(300)
        pkt = build_slot_gif_packet(data, slot=1)
        # size field at byte 5 (after 2-byte LEN + 2-byte CMD + 1 fixed byte)
        assert struct.unpack_from("<I", pkt, 5)[0] == 300

    def test_crc32_field(self) -> None:
        data = self._fake_gif(300)
        pkt = build_slot_gif_packet(data, slot=1)
        expected = zlib.crc32(data) & 0xFFFFFFFF
        assert struct.unpack_from("<I", pkt, 9)[0] == expected

    def test_gif_data_appended(self) -> None:
        data = self._fake_gif(100)
        pkt = build_slot_gif_packet(data, slot=1)
        assert pkt.endswith(data)

    def test_invalid_slot_raises(self) -> None:
        with pytest.raises((ValueError, Exception)):
            build_slot_gif_packet(self._fake_gif(), slot=0)
