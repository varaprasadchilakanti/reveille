# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`validate` on an unborn branch names a branch that has commits.

A repository whose current branch is a new orphan still has the commits of
its other branches. `validate` exits 1 there, as `generate` does, with the
reason `generate` gives.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def test_an_unborn_branch_beside_a_branch_with_commits(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "a")
    _git(tmp_path, "checkout", "-q", "--orphan", "fresh")

    validated = CliRunner().invoke(app, ["validate", "--repo", str(tmp_path)])
    generated = CliRunner().invoke(app, ["generate", "--quiet", "--repo", str(tmp_path), "-o", "-"])

    assert validated.exit_code == generated.exit_code == ExitCode.NEGATIVE, validated.stderr
    assert "contains no commits" not in validated.stderr, validated.stderr
    assert "--branch main" in validated.stderr, validated.stderr
    assert validated.stderr == generated.stderr, (validated.stderr, generated.stderr)


def test_a_repository_with_no_commit_at_all(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")

    result = CliRunner().invoke(app, ["validate", "--repo", str(tmp_path)])

    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    assert "contains no commits" in result.stderr, result.stderr
