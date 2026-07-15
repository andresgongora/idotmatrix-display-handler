"""Adjust calibrated gamma/gain params and optionally resend test pattern."""

from __future__ import annotations

import argparse
import asyncio
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
COLOR_PY = REPO_ROOT / "dmd" / "protocol" / "color.py"
BACKUP_DIR = REPO_ROOT / "spikes" / "calibration-archive"

PARAM_PATTERN = re.compile(
    r"return cls\._from_gamma\(\s*"
    r"([\d.]+),\s*([\d.]+),[^\n]*\n\s*"
    r"([\d.]+),\s*([\d.]+),[^\n]*\n\s*"
    r"([\d.]+),\s*([\d.]+),[^\n]*\n\s*"
    r"\)",
    re.DOTALL,
)


def read_params() -> dict[str, float]:
    match = PARAM_PATTERN.search(COLOR_PY.read_text())
    if not match:
        raise RuntimeError("Could not parse calibration params")
    values = [float(match.group(i)) for i in range(1, 7)]
    return {
        "r_gamma": values[0], "r_gain": values[1],
        "g_gamma": values[2], "g_gain": values[3],
        "b_gamma": values[4], "b_gain": values[5],
    }


def write_params(params: dict[str, float]) -> None:
    new_block = (
        f"return cls._from_gamma(\n"
        f"            {params['r_gamma']:.4f}, {params['r_gain']:.4f},   # R: gamma, gain\n"
        f"            {params['g_gamma']:.4f}, {params['g_gain']:.4f},   # G: gamma, gain\n"
        f"            {params['b_gamma']:.4f}, {params['b_gain']:.4f},   # B: gamma, gain\n"
        f"        )"
    )
    COLOR_PY.write_text(PARAM_PATTERN.sub(new_block, COLOR_PY.read_text()))


def backup() -> None:
    from datetime import datetime

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUP_DIR / f"color_{datetime.now():%Y%m%d_%H%M%S}.py"
    dst.write_text(COLOR_PY.read_text())
    print(f"Backup -> {dst.relative_to(REPO_ROOT)}")


def git_commit(params: dict[str, float]) -> None:
    subprocess.run(["git", "add", str(COLOR_PY)], cwd=REPO_ROOT, check=False)
    msg = (
        f"calib(color): tune gamma/gain "
        f"R({params['r_gamma']:.3f},{params['r_gain']:.3f}) "
        f"G({params['g_gamma']:.3f},{params['g_gain']:.3f}) "
        f"B({params['b_gamma']:.3f},{params['b_gain']:.3f})"
    )
    subprocess.run(["git", "commit", "-m", msg], cwd=REPO_ROOT, check=False)


async def send_test_pattern(mac: str) -> None:
    from dmd.tools.calibration.send_test import run as send_test_run

    await send_test_run(mac)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tune calibrated color params")
    parser.add_argument("--mac", default=None)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--commit", action="store_true")
    for channel in ("r", "g", "b"):
        parser.add_argument(f"--{channel}-gamma", type=float, default=0.0)
        parser.add_argument(f"--{channel}-gain", type=float, default=0.0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    params = read_params()

    if args.status:
        print(params)
        return

    deltas = {
        "r_gamma": args.r_gamma, "r_gain": args.r_gain,
        "g_gamma": args.g_gamma, "g_gain": args.g_gain,
        "b_gamma": args.b_gamma, "b_gain": args.b_gain,
    }
    changed = {key: value for key, value in deltas.items() if value != 0.0}
    if not changed and not args.mac:
        print("Nothing to do.")
        return

    for key, delta in changed.items():
        params[key] = round(params[key] + delta, 4)

    if args.apply or args.commit:
        backup()
        write_params(params)
    if args.commit:
        git_commit(params)
    if args.mac:
        asyncio.run(send_test_pattern(args.mac))


if __name__ == "__main__":
    main()
