# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0
"""A tab in a path is shown as `\\t`: printed raw it reads as spaces, a different name."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="Windows file names cannot hold a tab"),
]

_NAME = "b\tc.txt"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    for n in range(2):
        (path / _NAME).write_text(f"{n}\n", encoding="utf-8")
        (path / "a.txt").write_text(f"{n}\n", encoding="utf-8")
        _git(path, "add", "-A")
        _git(path, "commit", "-qm", f"c{n}")
    (path / _NAME).write_text("changed\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("argv", "shown"),
    [
        (["state"], "Modified: b\\tc.txt."),
        (["state", "--format", "markdown"], "Modified: `b\\tc.txt`"),
        (["changed-with", "a.txt"], "- b\\tc.txt: 2,"),
    ],
    ids=["state", "state-markdown", "changed-with"],
)
def test_a_tab_in_a_path_is_shown_as_an_escape(repo: Path, argv: list[str], shown: str) -> None:
    result = CliRunner().invoke(app, [*argv, "--repo", str(repo)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert shown in result.stdout
    assert "\t" not in result.stdout
