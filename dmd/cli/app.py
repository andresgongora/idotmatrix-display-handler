from __future__ import annotations

import typer

from dmd.cli.animation.app import app as animation_app
from dmd.cli.display.app import app as display_app

app = typer.Typer(help="DMD tool suite. Strict split: display control and animation prep.", no_args_is_help=True)
app.add_typer(display_app, name="display")
app.add_typer(animation_app, name="animation")


def main() -> None:
    app()


def display_main() -> None:
    display_app()


def animation_main() -> None:
    animation_app()
