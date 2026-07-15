from __future__ import annotations

import typer


def info(message: str) -> None:
    typer.echo(message)


def success(message: str) -> None:
    typer.secho(message, fg=typer.colors.GREEN)


def warning(message: str) -> None:
    typer.secho(message, fg=typer.colors.YELLOW, err=True)


def error(message: str) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)


def fail(message: str, *, code: int = 1) -> None:
    error(message)
    raise typer.Exit(code=code)
