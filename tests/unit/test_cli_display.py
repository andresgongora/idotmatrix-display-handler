from __future__ import annotations

from typer.testing import CliRunner

from dmd.cli.display.app import app

runner = CliRunner()


def test_display_help_lists_device_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "scan" in result.stdout
    assert "power" in result.stdout
    assert "brightness" in result.stdout
    assert "soft-reset" in result.stdout
    assert "factory-reset" in result.stdout
    assert "image" in result.stdout
    assert "gif" in result.stdout
    assert "memory" in result.stdout


def test_display_memory_help_lists_subcommands() -> None:
    result = runner.invoke(app, ["memory", "--help"])
    assert result.exit_code == 0
    assert "save" in result.stdout
    assert "show" in result.stdout
    assert "list" in result.stdout
    assert "clear-all" in result.stdout
