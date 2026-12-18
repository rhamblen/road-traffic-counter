"""The footer version must match the latest CHANGELOG section (see CLAUDE.md)."""

import re
from pathlib import Path

from app import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_matches_changelog():
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", log, re.M)
    if __version__.endswith("-dev"):
        assert "## [Unreleased]" in log
        base = __version__.removesuffix("-dev")
        assert base not in released, "a -dev version must be ahead of the last release"
    else:
        assert released and released[0] == __version__
