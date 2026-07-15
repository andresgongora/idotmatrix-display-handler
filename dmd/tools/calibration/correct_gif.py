"""Write device-corrected GIF bytes to local file for preview/diff."""

from __future__ import annotations

import argparse
from pathlib import Path

from dmd.protocol.color import ColorCorrection
from dmd.protocol.gif import load_gif


def correct_gif(source: Path, output: Path, *, fps: float | None = None, loops: int = 0) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    gif_bytes = load_gif(
        source,
        fps=fps,
        correction=ColorCorrection.idm_calibrated(),
        loops=loops,
    )
    output.write_bytes(gif_bytes)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Apply IDM device color correction to GIF and save locally"
    )
    parser.add_argument("source", type=Path, help="Input GIF path")
    parser.add_argument("--out", required=True, type=Path, help="Output GIF path")
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Override frame rate. Default: preserve source durations.",
    )
    parser.add_argument(
        "--loops",
        type=int,
        default=0,
        help="Loop count in written GIF. Default 0 = infinite.",
    )
    args = parser.parse_args()
    correct_gif(args.source, args.out, fps=args.fps, loops=args.loops)
    print(f"Corrected GIF written: {args.out}")


if __name__ == "__main__":
    main()
