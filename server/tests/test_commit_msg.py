"""Tests of the commit message check in `.husky/commit_msg.py`."""

import runpy
from collections.abc import Callable
from pathlib import Path

import pytest

is_valid: Callable[[str], bool] = runpy.run_path(
    (Path(__file__).parents[2] / ".husky" / "commit_msg.py").as_posix(),
)["is_valid"]


@pytest.mark.parametrize(
    "message",
    ["feat: add login", "fix(api)!: rename route\n\nBody", "Merge branch 'main'", 'Revert "feat: add login"', ""],
)
def test_accepts(message: str) -> None:
    assert is_valid(message)


@pytest.mark.parametrize("message", ["Add login", "feat add login", "feat:", "feature: add login", "Feat: add login"])
def test_rejects(message: str) -> None:
    assert not is_valid(message)
