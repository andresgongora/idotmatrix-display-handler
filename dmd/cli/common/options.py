from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

MacOption = Annotated[
    str,
    typer.Option(..., "--mac", help="Device Bluetooth MAC address"),
]

CorrectionOption = Annotated[
    bool,
    typer.Option(
        "--correction/--no-correction",
        help="Apply calibrated color correction",
    ),
]

ExistingPathArg = Annotated[
    Path,
    typer.Argument(..., exists=True, dir_okay=False, readable=True),
]

OutputPathOption = Annotated[
    Path,
    typer.Option(..., "--out", help="Output file path"),
]
