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


def test_factory_reset_without_yes_fails() -> None:
    result = runner.invoke(app, ["factory-reset", "--mac", "AA:BB:CC:DD:EE:FF"])
    assert result.exit_code != 0 or "Refusing" in result.stdout


def test_memory_clear_all_without_yes_fails() -> None:
    result = runner.invoke(app, ["memory", "clear-all", "--mac", "AA:BB:CC:DD:EE:FF"])
    assert result.exit_code != 0 or "Refusing" in result.stdout


def test_power_help() -> None:
    result = runner.invoke(app, ["power", "--help"])
    assert result.exit_code == 0
    assert "--mac" in result.stdout


def test_brightness_help() -> None:
    result = runner.invoke(app, ["brightness", "--help"])
    assert result.exit_code == 0
    assert "--mac" in result.stdout


def test_clock_help() -> None:
    result = runner.invoke(app, ["clock", "--help"])
    assert result.exit_code == 0
    assert "--style" in result.stdout
    assert "--date" in result.stdout
    assert "--24h" in result.stdout


def test_image_help() -> None:
    result = runner.invoke(app, ["image", "--help"])
    assert result.exit_code == 0
    assert "--mac" in result.stdout
    assert "--correction" in result.stdout


def test_gif_help() -> None:
    result = runner.invoke(app, ["gif", "--help"])
    assert result.exit_code == 0
    assert "--fps" in result.stdout


def test_memory_save_help() -> None:
    result = runner.invoke(app, ["memory", "save", "--help"])
    assert result.exit_code == 0
    assert "--slot" in result.stdout
    assert "--loops" in result.stdout


def test_memory_show_help() -> None:
    result = runner.invoke(app, ["memory", "show", "--help"])
    assert result.exit_code == 0


def test_flip_help() -> None:
    result = runner.invoke(app, ["flip", "--help"])
    assert result.exit_code == 0
    assert "--on" in result.stdout or "--off" in result.stdout


def test_freeze_help() -> None:
    result = runner.invoke(app, ["freeze", "--help"])
    assert result.exit_code == 0


def test_color_help() -> None:
    result = runner.invoke(app, ["color", "--help"])
    assert result.exit_code == 0
