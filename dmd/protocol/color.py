"""
protocol/color.py — Color correction for IDM LED pixel display.

The IDM display has strongly non-linear LED response — each channel follows
a power law rather than a linear transfer function. Without correction, low
values appear too bright and the ramp compresses at the top.

Correction inverts the measured display response per channel:

    display model:   observed = gain * (sent/255)^gamma * 255
    correction:      sent = 255 * (target / (255*gain))^(1/gamma)

All channels are normalized to R's output scale before fitting, so the gain
parameters encode both display sensitivity and white balance.

Usage::

    from dmd.protocol.color import ColorCorrection

    # Recommended: calibrated for IDM-2E1463
    cc = ColorCorrection.idm_calibrated()

    # Passthrough (no correction)
    cc = ColorCorrection.neutral()

    # Via Display (applies correction to all images/GIFs automatically)
    async with Display(mac, correction=ColorCorrection.idm_calibrated()) as d:
        await d.show_image("photo.png")
        await d.show_gif_now("anim.gif")

To fine-tune::

    uv run python calibration/tune.py --status
    uv run python calibration/tune.py --mac <MAC> --r-gamma +0.05
    uv run python calibration/tune.py --mac <MAC> --r-gamma +0.05 --apply --commit
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image


@dataclass
class ColorCorrection:
    """Per-channel power-law color correction for the IDM LED display.

    Simple usage: use the class methods (``idm_calibrated()``, ``neutral()``).
    Advanced: construct with shared ``gamma`` + per-channel ``r/g/b_gamma`` overrides.

    Attributes:
        gamma:   Shared gamma exponent for all channels.
        r_gain:  Red output multiplier (0–1+).
        g_gain:  Green output multiplier.
        b_gain:  Blue output multiplier.
        r_gamma: Per-channel gamma for red (overrides ``gamma`` when set).
        g_gamma: Per-channel gamma for green.
        b_gamma: Per-channel gamma for blue.
    """

    gamma:   float = 1.0
    r_gain:  float = 1.0
    g_gain:  float = 1.0
    b_gain:  float = 1.0
    r_gamma: float | None = None
    g_gamma: float | None = None
    b_gamma: float | None = None

    _r_lut: list[int] = field(default_factory=list, init=False, repr=False)
    _g_lut: list[int] = field(default_factory=list, init=False, repr=False)
    _b_lut: list[int] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        rg = self.r_gamma if self.r_gamma is not None else self.gamma
        gg = self.g_gamma if self.g_gamma is not None else self.gamma
        bg = self.b_gamma if self.b_gamma is not None else self.gamma
        self._r_lut = self._build_lut(rg, self.r_gain)
        self._g_lut = self._build_lut(gg, self.g_gain)
        self._b_lut = self._build_lut(bg, self.b_gain)

    # ── Internal ───────────────────────────────────────────────────────────

    @staticmethod
    def _build_lut(gamma: float, gain: float) -> list[int]:
        """256-entry forward LUT: input v → corrected output."""
        lut = []
        for v in range(256):
            if v == 0:
                lut.append(0)
            else:
                lut.append(max(0, min(255, round(((v / 255.0) ** gamma) * gain * 255.0))))
        return lut

    @classmethod
    def _from_gamma(
        cls,
        r_gamma: float, r_gain: float,
        g_gamma: float, g_gain: float,
        b_gamma: float, b_gain: float,
    ) -> "ColorCorrection":
        """Build calibrated correction from per-channel inverse power-law fits.

        Correction inverts the display's measured response:
            sent = 255 * (target / (255 * gain)) ^ (1/gamma)

        Channels are normalized to R's output scale before fitting, so gains
        encode both sensitivity and white balance — no separate wb parameter.
        """
        def inv_lut(gamma: float, gain: float) -> list[int]:
            lut = []
            for t in range(256):
                if t == 0:
                    lut.append(0)
                else:
                    arg = t / (255.0 * gain)
                    lut.append(0 if arg <= 0 else
                               max(0, min(255, round(255.0 * (arg ** (1.0 / gamma))))))
            return lut

        obj = cls.__new__(cls)
        # Set dataclass fields to neutral defaults (not used in this mode)
        object.__setattr__(obj, 'gamma',   1.0)
        object.__setattr__(obj, 'r_gain',  1.0)
        object.__setattr__(obj, 'g_gain',  1.0)
        object.__setattr__(obj, 'b_gain',  1.0)
        object.__setattr__(obj, 'r_gamma', None)
        object.__setattr__(obj, 'g_gamma', None)
        object.__setattr__(obj, 'b_gamma', None)
        object.__setattr__(obj, '_r_lut', inv_lut(r_gamma, r_gain))
        object.__setattr__(obj, '_g_lut', inv_lut(g_gamma, g_gain))
        object.__setattr__(obj, '_b_lut', inv_lut(b_gamma, b_gain))
        return obj

    # ── Apply ──────────────────────────────────────────────────────────────

    def apply(self, img: Image.Image) -> Image.Image:
        """Apply color correction to a PIL Image, return corrected RGBA image."""
        rgba = img.convert("RGBA")
        pixels = rgba.load()
        rl, gl, bl = self._r_lut, self._g_lut, self._b_lut
        for y in range(rgba.height):
            for x in range(rgba.width):
                r, g, b, a = pixels[x, y]   # type: ignore[index]
                pixels[x, y] = (rl[r], gl[g], bl[b], a)  # type: ignore[index]
        return rgba

    # ── Presets ────────────────────────────────────────────────────────────

    @classmethod
    def neutral(cls) -> "ColorCorrection":
        """Passthrough — no correction. Useful for before/after comparison."""
        return cls(gamma=1.0)

    @classmethod
    def idm_calibrated(cls) -> "ColorCorrection":
        """Calibrated correction for IDM-2E1463 (Shenzhen Heaton iDotMatrix).

        Current parameters (v3, 2026-07-06):
          R: gamma=0.8286  gain=0.9281
          G: gamma=0.8434  gain=1.1742
          B: gamma=0.7910  gain=1.4667

        v3 rationale (2026-07-06):
          v1 R/G parameters gave good skin tones, browns, and warm colors.
          Only change from v1: B gain raised 1.2152 → 1.4667.

          Problem: #224137 (warm dark green) appeared too blue (+12 B units).
          Cause: display B channel is more sensitive than v1 model assumed at low values.
          Fitted actual B gain from perceptual sample: observed = 1.47 * (sent/255)^0.79 * 255.
          Fix: raising B correction gain to 1.47 sends less B → display shows correct level.
          Result: orange B error 12 → ~1 unit. Visually confirmed on device 2026-07-06.

          Known residual: #a0fffa (bright cyan) still appears near-white.
          Cause: B saturates physically at sent≥~170 (target≥~85 with gain=1.47).
          Cyan B=250 always clips to 255 — no correction can fix this.
          Cyan R/G errors (+43/-26) are real but fixing them broke skin/browns in v2 experiments.
          Decision: leave R/G at v1 values. They work well across the broad color space.
          Cyan is a known exception; accept the limitation.

        Previous attempts (failed — do not retry without new device measurements):
          v2 (2026-07-06): changed R gain 0.93→1.22, G gain 1.17→1.05. Fixed cyan/orange hue
            but broke skin tones (green cast) and gray ramp (brownish darks).
          v3a (2026-07-06): v2 + G gain→1.12 + B gamma 0.79→0.86 / gain 1.47→1.17. Neutral gray
            math looked good but perceptual result on device still wrong for skin/colors.
          Root cause of v2/v3a failures: display R/G response is non-uniform across level ranges.
          Two-point perceptual fits overfitted to those specific colors. R/G correction from
          gray-ramp (v1) is empirically better across the broad color space.

        To revert to v1 (identical R/G, only B differs):
          B: gamma=0.7910  gain=1.2152
          (original camera gray-ramp fit; orange B appears ~12 units too blue)

        Hardware notes:
          - No PWM minimum duty cycle — very low values are reproducible.
          - B saturates at sent≥~170 (target≥~85 with gain=1.47). Unfixable physically.

        See ``dmd/tools/calibration/tune.py`` for the tuning procedure.
        """
        return cls._from_gamma(
            0.8286, 0.9281,   # R: gamma, gain  (v1 — good for skin/warm colors)
            0.8434, 1.1742,   # G: gamma, gain  (v1 — good for skin/warm colors)
            0.7910, 1.4667,   # B: gamma, gain  (B gain raised from v1's 1.2152)
        )
