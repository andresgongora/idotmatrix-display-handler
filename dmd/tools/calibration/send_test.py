"""Send standard color test pattern to display."""

from __future__ import annotations

import argparse
import asyncio

from PIL import Image, ImageDraw

from dmd import Display
from dmd.protocol.color import ColorCorrection

LEVELS = [0, 36, 73, 109, 146, 182, 219, 255]

ROWS = [
    [(v, 0, 0) for v in LEVELS],
    [(0, v, 0) for v in LEVELS],
    [(0, 0, v) for v in LEVELS],
    [(v, v, v) for v in LEVELS],
    [(255, v, 0) for v in LEVELS],
    [(255, 128, 0), (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 255, 255), (128, 128, 128), (255, 128, 128), (128, 255, 128)],
    [(255, 200, 150), (220, 170, 110), (180, 100, 50), (255, 100, 0), (200, 200, 100), (100, 200, 200), (100, 100, 255), (200, 100, 255)],
    [(255, 255, 255), (0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (0, 255, 255), (255, 0, 255)],
]


def make_image(cc: ColorCorrection) -> Image.Image:
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    for row_idx, row in enumerate(ROWS):
        for col, (red, green, blue) in enumerate(row):
            pixel = Image.new("RGBA", (1, 1), (red, green, blue, 255))
            corr_red, corr_green, corr_blue, _ = cc.apply(pixel).getpixel((0, 0))
            draw.rectangle([col * 4, row_idx * 4, col * 4 + 3, row_idx * 4 + 3], fill=(corr_red, corr_green, corr_blue, 255))
    return img


async def run(mac: str) -> None:
    img = make_image(ColorCorrection.idm_calibrated())
    async with Display(mac) as display:
        await display.show_image(img)


def main() -> None:
    parser = argparse.ArgumentParser(description="Send calibration test pattern")
    parser.add_argument("--mac", required=True)
    asyncio.run(run(parser.parse_args().mac))


if __name__ == "__main__":
    main()
