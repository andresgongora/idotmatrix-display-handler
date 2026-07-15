from __future__ import annotations

from typer.testing import CliRunner

from dmd.cli.app import app

runner = CliRunner()


def test_root_help_lists_strict_split_namespaces() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "display" in result.stdout
    assert "animation" in result.stdout
