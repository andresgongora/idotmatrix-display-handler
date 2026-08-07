"""
Unit tests for protocol/image.py and protocol/gif.py — no hardware, no BLE.
"""

import io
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


# ---------------------------------------------------------------------------
# image.py — load_png
# ---------------------------------------------------------------------------

class TestLoadPng:
    def test_returns_png_bytes(self, tmp_path) -> None:
        from dmd.protocol.image import load_png
        img = Image.new("RGB", (64, 64), (255, 0, 0))
        p = tmp_path / "src.png"
        img.save(p)
        result = load_png(p)
        assert result[:8] == b"\x89PNG\r\n\x1a\n"

    def test_resize_to_32x32(self, tmp_path) -> None:
        from dmd.protocol.image import load_png
        img = Image.new("RGBA", (200, 200), (0, 255, 0, 255))
        p = tmp_path / "big.png"
        img.save(p)
        result = load_png(p)
        decoded = Image.open(io.BytesIO(result))
        assert decoded.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)


# ---------------------------------------------------------------------------
# image.py — build_image_payload edge cases
# ---------------------------------------------------------------------------

class TestBuildImagePayloadEdgeCases:
    def _fake(self, size: int) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_exact_chunk_boundary(self) -> None:
        data = self._fake(4096)
        payload = build_image_payload(data)
        idk = struct.unpack_from("<h", payload, 0)[0]
        assert idk == 4096 + 1

    def test_two_chunks_exact_boundary(self) -> None:
        data = self._fake(4097)
        payload = build_image_payload(data)
        idk = struct.unpack_from("<h", payload, 0)[0]
        assert idk == 4097 + 2

    def test_total_length_two_chunks(self) -> None:
        data = self._fake(4097)
        payload = build_image_payload(data)
        assert len(payload) == 9 + 4096 + 9 + 1

    def test_multi_chunk_idk_field(self) -> None:
        data = self._fake(5000)
        payload = build_image_payload(data)
        idk = struct.unpack_from("<h", payload, 0)[0]
        assert idk == 5000 + 2

    def test_second_chunk_png_len_same(self) -> None:
        data = self._fake(5000)
        payload = build_image_payload(data)
        second_start = 9 + 4096
        assert struct.unpack_from("<I", payload, second_start + 5)[0] == 5000


# ---------------------------------------------------------------------------
# gif.py — extended
# ---------------------------------------------------------------------------

class TestBuildGifChunksEdgeCases:
    def _fake(self, size: int) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_exact_4096_single_chunk(self) -> None:
        chunks = build_gif_chunks(self._fake(4096))
        assert len(chunks) == 1

    def test_4097_two_chunks(self) -> None:
        chunks = build_gif_chunks(self._fake(4097))
        assert len(chunks) == 2

    def test_second_chunk_data_size(self) -> None:
        data = self._fake(5000)
        chunks = build_gif_chunks(data)
        second_data = chunks[1][16:]
        assert len(second_data) == 5000 - 4096

    def test_all_chunks_have_same_crc(self) -> None:
        data = self._fake(8000)
        chunks = build_gif_chunks(data)
        expected_crc = zlib.crc32(data) & 0xFFFFFFFF
        for chunk in chunks:
            assert struct.unpack_from("<I", chunk, 9)[0] == expected_crc

    def test_all_chunks_have_same_gif_len(self) -> None:
        data = self._fake(8000)
        chunks = build_gif_chunks(data)
        for chunk in chunks:
            assert struct.unpack_from("<I", chunk, 5)[0] == 8000


class TestBuildPersistentGifChunksExtended:
    def _fake(self, size: int) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_multi_chunk_continuation_flag(self) -> None:
        chunks = build_persistent_gif_chunks(self._fake(5000))
        assert chunks[0][4] == 0x00
        assert chunks[1][4] == 0x02

    def test_time_sign_default(self) -> None:
        pkt = build_persistent_gif_chunks(b"abc")[0]
        assert pkt[13:15] == b"\x05\x00"

    def test_custom_time_sign(self) -> None:
        pkt = build_persistent_gif_chunks(b"abc", time_sign=0x0A0B)[0]
        assert struct.unpack_from(">H", pkt, 13)[0] == 0x0A0B

    def test_slot_index_wraps_at_256(self) -> None:
        pkt = build_persistent_gif_chunks(b"abc", slot_index=256)[0]
        assert pkt[15] == 0


class TestBuildSlotGifPacketExtended:
    def _fake_gif(self, size: int = 200) -> bytes:
        return (bytes(range(256)) * ((size // 256) + 1))[:size]

    def test_slot_100(self) -> None:
        pkt = build_slot_gif_packet(self._fake_gif(), slot=100)
        assert pkt[-200 - 1] == 100

    def test_slot_255(self) -> None:
        pkt = build_slot_gif_packet(self._fake_gif(), slot=255)
        assert pkt[-200 - 1] == 255

    def test_slot_0_raises(self) -> None:
        with pytest.raises(ValueError):
            build_slot_gif_packet(self._fake_gif(), slot=0)

    def test_slot_256_raises(self) -> None:
        with pytest.raises(ValueError):
            build_slot_gif_packet(self._fake_gif(), slot=256)

    def test_total_len_field(self) -> None:
        data = self._fake_gif(100)
        pkt = build_slot_gif_packet(data, slot=1)
        expected_len = 2 + 2 + 1 + 4 + 4 + 1 + 1 + 100
        assert struct.unpack_from("<H", pkt, 0)[0] == expected_len

    def test_fixed_bytes(self) -> None:
        pkt = build_slot_gif_packet(self._fake_gif(50), slot=1)
        assert pkt[4] == 0x00
        assert pkt[13] == 0x00


class TestEncodeGifInternal:
    def test_loops_nonzero(self) -> None:
        from dmd.protocol.gif import _encode_gif
        frames = [Image.new("RGBA", (32, 32), (i * 40, 0, 0, 255)) for i in range(3)]
        gif = _encode_gif(frames, [100, 100, 100], loops=5)
        assert gif[:6] == b"GIF89a"
        assert b"NETSCAPE" in gif

    def test_disposal_method(self) -> None:
        from dmd.protocol.gif import _encode_gif
        frames = [Image.new("RGBA", (32, 32), (255, 0, 0, 255))]
        gif = _encode_gif(frames, [100])
        assert gif[:6] == b"GIF89a"


class TestMakePlaylistGif:
    def _make_gif_bytes(self, n: int = 3, size: tuple = (32, 32)) -> bytes:
        frames = [Image.new("RGBA", size, (i * 40, 0, 0, 255)) for i in range(n)]
        buf = io.BytesIO()
        frames[0].save(
            buf, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100] * n, disposal=2,
        )
        return buf.getvalue()

    def test_returns_gif_bytes(self) -> None:
        from dmd.protocol.gif import make_playlist_gif
        gif = make_playlist_gif([self._make_gif_bytes()], loops_per_clip=2)
        assert gif[:6] == b"GIF89a"

    def test_multiple_clips(self) -> None:
        from dmd.protocol.gif import make_playlist_gif
        clip1 = self._make_gif_bytes(2)
        clip2 = self._make_gif_bytes(3)
        gif = make_playlist_gif([clip1, clip2], loops_per_clip=1)
        decoded = Image.open(io.BytesIO(gif))
        assert decoded.n_frames == 5

    def test_loops_per_clip(self) -> None:
        from dmd.protocol.gif import make_playlist_gif
        clip = self._make_gif_bytes(2)
        gif = make_playlist_gif([clip], loops_per_clip=3)
        decoded = Image.open(io.BytesIO(gif))
        assert decoded.n_frames == 6

    def test_frame_list_clip(self) -> None:
        from dmd.protocol.gif import make_playlist_gif
        frames = [Image.new("RGBA", (32, 32), (0, i * 80, 0, 255)) for i in range(2)]
        gif = make_playlist_gif([frames], fps=10.0, loops_per_clip=1)
        assert gif[:6] == b"GIF89a"

    def test_mixed_clips(self) -> None:
        from dmd.protocol.gif import make_playlist_gif
        gif_bytes = self._make_gif_bytes(2)
        frame_list = [Image.new("RGBA", (32, 32), (0, 0, 255, 255))]
        gif = make_playlist_gif([gif_bytes, frame_list], fps=5.0, loops_per_clip=1)
        assert gif[:6] == b"GIF89a"


class TestLoadGif:
    def test_load_gif_returns_bytes(self, tmp_path) -> None:
        from dmd.protocol.gif import load_gif
        frames = [Image.new("RGBA", (64, 64), (i * 80, 0, 0, 255)) for i in range(3)]
        p = tmp_path / "anim.gif"
        frames[0].save(
            p, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100] * 3, disposal=2,
        )
        result = load_gif(p)
        assert result[:6] == b"GIF89a"

    def test_load_gif_with_fps(self, tmp_path) -> None:
        from dmd.protocol.gif import load_gif
        frames = [Image.new("RGBA", (32, 32), (i * 80, 0, 0, 255)) for i in range(2)]
        p = tmp_path / "anim.gif"
        frames[0].save(
            p, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100, 100], disposal=2,
        )
        result = load_gif(p, fps=10.0)
        decoded = Image.open(io.BytesIO(result))
        decoded.seek(0)
        assert decoded.info.get("duration", 0) == 100

    def test_load_gif_with_loops(self, tmp_path) -> None:
        from dmd.protocol.gif import load_gif
        frames = [Image.new("RGBA", (32, 32), (i * 80, 0, 0, 255)) for i in range(2)]
        p = tmp_path / "anim.gif"
        frames[0].save(
            p, format="GIF", save_all=True, append_images=frames[1:],
            loop=0, duration=[100, 100], disposal=2,
        )
        result = load_gif(p, loops=5)
        assert b"NETSCAPE" in result
