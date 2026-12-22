# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A CR or line feed in a CSV cell is an escape: one row per line, the same in a file and on stdout."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(sys.platform == "win32", reason="Windows names hold no CR or line feed"),
]

_NAMES = {"n\nl": "n\\u000al", "c\rr": "c\\u000dr"}


@pytest.fixture
def parent(tmp_path: Path) -> Path:
    for name in _NAMES:
        repo = tmp_path / name
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
        (repo / "a").write_text("a", encoding="utf-8")
        subprocess.run(["git", "add", "a"], cwd=repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "a"],
            cwd=repo,
            check=True,
        )
    return tmp_path


def test_each_repository_is_one_line_with_its_breaks_escaped(parent: Path) -> None:
    result = CliRunner().invoke(app, ["repos", str(parent), "--format", "csv"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 1 + len(_NAMES), lines
    cells = {line.split(",", 1)[0] for line in lines[1:]}
    assert cells == set(_NAMES.values())
