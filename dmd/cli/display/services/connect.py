from __future__ import annotations

from dmd import Display
from dmd.protocol.color import ColorCorrection


def make_display(mac: str, *, correction: bool = True) -> Display:
    cc = ColorCorrection.idm_calibrated() if correction else ColorCorrection.neutral()
    return Display(mac, correction=cc)
