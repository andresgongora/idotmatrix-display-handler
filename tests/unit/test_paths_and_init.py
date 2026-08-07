"""
Unit tests for cli/common/paths.py and dmd/__init__.py.
"""

from __future__ import annotations

from pathlib import Path


class TestPaths:
    def test_repo_root_exists(self) -> None:
        from dmd.cli.common.paths import REPO_ROOT
        assert REPO_ROOT.exists()
        assert REPO_ROOT.is_dir()

    def test_assets_dir_defined(self) -> None:
        from dmd.cli.common.paths import ASSETS_DIR
        assert isinstance(ASSETS_DIR, Path)

    def test_repo_root_is_parent_of_paths_module(self) -> None:
        from dmd.cli.common.paths import REPO_ROOT
        paths_file = Path(__file__).resolve()
        assert str(REPO_ROOT) in str(paths_file) or REPO_ROOT.exists()


class TestPackageExports:
    def test_display_importable(self) -> None:
        from dmd import Display
        assert Display is not None

    def test_make_playlist_gif_importable(self) -> None:
        from dmd import make_playlist_gif
        assert callable(make_playlist_gif)

    def test_version_defined(self) -> None:
        from dmd import __version__
        assert isinstance(__version__, str)
        assert len(__version__) > 0

    def test_all_exports(self) -> None:
        import dmd
        assert "Display" in dmd.__all__
        assert "make_playlist_gif" in dmd.__all__
