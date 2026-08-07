"""
Unit tests for protocol/color.py — no hardware, no BLE.
"""

from PIL import Image

from dmd.protocol.color import ColorCorrection


class TestSharedGammaLUT:
    def test_neutral_passthrough(self) -> None:
        cc = ColorCorrection.neutral()
        for v in [0, 64, 128, 200, 255]:
            assert cc._r_lut[v] == v
            assert cc._g_lut[v] == v
            assert cc._b_lut[v] == v

    def test_gamma_above_one_darkens_midtones(self) -> None:
        # gamma > 1 → (0.5)^2 = 0.25 → darker output at mid-input
        cc = ColorCorrection(gamma=2.0)
        assert cc._r_lut[128] < 128

    def test_gamma_below_one_brightens_midtones(self) -> None:
        # gamma < 1 → (0.5)^0.5 = 0.71 → brighter output at mid-input
        cc = ColorCorrection(gamma=0.5)
        assert cc._r_lut[128] > 128

    def test_zero_stays_zero(self) -> None:
        cc = ColorCorrection(gamma=2.4)
        assert cc._r_lut[0] == 0 and cc._g_lut[0] == 0 and cc._b_lut[0] == 0

    def test_gain_reduces_output(self) -> None:
        cc = ColorCorrection(gamma=1.0, g_gain=0.5)
        assert cc._g_lut[200] < 110

    def test_lut_has_256_entries(self) -> None:
        cc = ColorCorrection()
        assert len(cc._r_lut) == 256 and len(cc._g_lut) == 256 and len(cc._b_lut) == 256


class TestPerChannelGamma:
    def test_per_channel_overrides_shared(self) -> None:
        cc = ColorCorrection(gamma=1.0, r_gamma=2.0)
        assert cc._r_lut[128] < 128   # r uses gamma=2.0 → darker
        assert cc._g_lut[128] == 128  # g uses shared gamma=1.0 → passthrough

    def test_independent_channels(self) -> None:
        cc = ColorCorrection(r_gamma=0.5, g_gamma=1.0, b_gamma=2.0)
        assert cc._r_lut[128] > 128   # 0.5 → brightens
        assert cc._g_lut[128] == 128  # 1.0 → passthrough
        assert cc._b_lut[128] < 128   # 2.0 → darkens


class TestFromGamma:
    """Tests for _from_gamma() inverse correction path."""

    def test_zero_stays_zero(self) -> None:
        cc = ColorCorrection._from_gamma(0.5, 1.0, 0.5, 1.0, 0.5, 1.0)
        assert cc._r_lut[0] == 0 and cc._g_lut[0] == 0 and cc._b_lut[0] == 0

    def test_255_maps_to_255_with_unit_gain(self) -> None:
        cc = ColorCorrection._from_gamma(0.65, 1.0, 0.65, 1.0, 0.65, 1.0)
        assert cc._r_lut[255] == 255

    def test_lut_is_monotone(self) -> None:
        cc = ColorCorrection._from_gamma(0.65, 0.93, 0.72, 1.10, 0.65, 1.22)
        for lut, name in [(cc._r_lut, "R"), (cc._g_lut, "G"), (cc._b_lut, "B")]:
            for i in range(1, 256):
                assert lut[i] >= lut[i - 1], f"{name} LUT not monotone at {i}"

    def test_inverse_compresses_midtones(self) -> None:
        # Display gamma < 1 → display over-amplifies low values.
        # Inverse correction should send LESS than target for mid values.
        cc = ColorCorrection._from_gamma(0.5, 1.0, 0.5, 1.0, 0.5, 1.0)
        # For display gamma=0.5: obs=1*(sent/255)^0.5*255, so sent=(target/255)^2*255
        # At target=128: sent=(128/255)^2*255 ≈ 64
        assert cc._r_lut[128] < 100

    def test_gain_affects_output(self) -> None:
        # Higher gain → display already bright → send less
        cc_high = ColorCorrection._from_gamma(0.65, 1.5, 0.65, 1.5, 0.65, 1.5)
        cc_low  = ColorCorrection._from_gamma(0.65, 0.7, 0.65, 0.7, 0.65, 0.7)
        # High gain → display bright → need less sent → smaller LUT values
        assert cc_high._r_lut[128] < cc_low._r_lut[128]


class TestCalibratedPreset:
    def test_exists_with_three_luts(self) -> None:
        cc = ColorCorrection.idm_calibrated()
        assert len(cc._r_lut) == 256
        assert len(cc._g_lut) == 256
        assert len(cc._b_lut) == 256

    def test_all_luts_monotone(self) -> None:
        cc = ColorCorrection.idm_calibrated()
        for lut, name in [(cc._r_lut, "R"), (cc._g_lut, "G"), (cc._b_lut, "B")]:
            for i in range(1, 256):
                assert lut[i] >= lut[i - 1], f"{name} not monotone at {i}"

    def test_black_stays_zero(self) -> None:
        cc = ColorCorrection.idm_calibrated()
        assert cc._r_lut[0] == 0 and cc._g_lut[0] == 0 and cc._b_lut[0] == 0

    def test_white_balance_midtones(self) -> None:
        # v3: v1 R/G gray-ramp fit. R gain<1 → sends MORE R; G/B gains>1 → send LESS.
        # So R_sent > G_sent > B_sent at any mid-gray input.
        # Display compensates via its own per-channel response — not tested here.
        cc = ColorCorrection.idm_calibrated()
        assert cc._r_lut[128] > cc._g_lut[128]   # R gain<1 → sends more
        assert cc._g_lut[128] > cc._b_lut[128]   # G gain < B gain → G sends more
        assert cc._r_lut[128] < 128               # all channels still compress vs input
        assert cc._g_lut[128] < 128
        assert cc._b_lut[128] < 128

    def test_compression_at_mids(self) -> None:
        # All channels send less than raw input (display over-amplifies in all channels).
        cc = ColorCorrection.idm_calibrated()
        assert cc._r_lut[128] < 128
        assert cc._g_lut[128] < 128
        assert cc._b_lut[128] < 128


class TestApply:
    def test_returns_rgba(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGB", (32, 32), (200, 100, 50))
        assert cc.apply(img).mode == "RGBA"

    def test_neutral_preserves_values(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGBA", (4, 4), (200, 100, 50, 255))
        r, g, b, a = cc.apply(img).getpixel((0, 0))
        assert r == 200 and g == 100 and b == 50 and a == 255

    def test_preserves_alpha(self) -> None:
        cc = ColorCorrection(gamma=2.0)
        img = Image.new("RGBA", (4, 4), (200, 200, 200, 128))
        _, _, _, a = cc.apply(img).getpixel((0, 0))
        assert a == 128

    def test_calibrated_orange_has_no_blue(self) -> None:
        cc = ColorCorrection.idm_calibrated()
        img = Image.new("RGBA", (4, 4), (255, 128, 0, 255))
        r, g, b, a = cc.apply(img).getpixel((0, 0))
        assert b == 0   # no blue in orange


class TestPresets:
    def test_neutral_is_passthrough(self) -> None:
        cc = ColorCorrection.neutral()
        assert cc.gamma == 1.0
        assert cc._r_lut[128] == 128

    def test_calibrated_differs_from_neutral(self) -> None:
        cc = ColorCorrection.idm_calibrated()
        neutral = ColorCorrection.neutral()
        assert cc._r_lut[128] != neutral._r_lut[128]


class TestBuildLut:
    def test_clamps_at_255(self) -> None:
        cc = ColorCorrection(gamma=1.0, r_gain=2.0)
        assert cc._r_lut[255] == 255

    def test_clamps_at_0(self) -> None:
        cc = ColorCorrection(gamma=1.0, r_gain=0.0)
        assert cc._r_lut[0] == 0
        assert cc._r_lut[128] == 0

    def test_high_gain_clamps_output(self) -> None:
        cc = ColorCorrection(gamma=0.5, r_gain=3.0)
        for v in cc._r_lut:
            assert 0 <= v <= 255


class TestApplyEdgeCases:
    def test_rgb_input_converted(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGB", (4, 4), (200, 100, 50))
        result = cc.apply(img)
        assert result.mode == "RGBA"
        r, g, b, a = result.getpixel((0, 0))
        assert r == 200 and g == 100 and b == 50 and a == 255

    def test_l_mode_input(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("L", (4, 4), 128)
        result = cc.apply(img)
        assert result.mode == "RGBA"

    def test_1x1_image(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGBA", (1, 1), (255, 128, 0, 200))
        result = cc.apply(img)
        r, g, b, a = result.getpixel((0, 0))
        assert r == 255 and g == 128 and b == 0 and a == 200

    def test_large_image(self) -> None:
        cc = ColorCorrection.neutral()
        img = Image.new("RGBA", (100, 100), (50, 100, 150, 255))
        result = cc.apply(img)
        assert result.size == (100, 100)
