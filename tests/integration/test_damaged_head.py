# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A HEAD whose commit is missing is a damaged repository, not an unborn branch.

`brief` read it as unborn: exit 1, and advice to name the branch it was already on.
"""

from __future__ import annotations

import stat
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _delete_object(repo: Path, sha: str) -> None:
    """Delete a loose object. Git writes them read-only, which Windows will not delete."""
    path = repo / ".git" / "objects" / sha[:2] / sha[2:]
    path.chmod(stat.S_IWRITE | stat.S_IREAD)
    path.unlink()


@pytest.fixture
def damaged(tmp_path: Path) -> Path:
    """One commit, whose object file is then deleted."""
    repo = tmp_path / "damaged"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "a.py").write_text("1", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=repo,
        check=True,
    )
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    _delete_object(repo, sha)
    return repo


@pytest.mark.parametrize(
    "command",
    [
        ["brief", "--since", "2000-01-01"],
        ["summary"],
        ["who-changed", "a.py"],
        ["changed-with", "a.py"],
        ["validate"],
        ["state"],
    ],
    ids=lambda command: command[0],
)
def test_every_command_says_the_repository_is_damaged(damaged: Path, command: list[str]) -> None:
    result = CliRunner().invoke(app, [*command, "--repo", str(damaged)])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "the repository is damaged" in result.stderr
    assert "--branch" not in result.stderr


def test_a_missing_old_commit_is_reported_without_git_s_output(tmp_path: Path) -> None:
    """The message gave Git's command line and stdout, which held authors' addresses."""
    repo = tmp_path / "holed"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    shas = []
    for n in range(1, 4):
        (repo / "a.py").write_text(str(n), encoding="utf-8")
        subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
        subprocess.run(
            ["git", "-c", f"user.name=P{n}", "-c", f"user.email=p{n}@e.test", "commit", "-qm", "c"],
            cwd=repo,
            check=True,
        )
        shas.append(
            subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()
        )
    _delete_object(repo, shas[0])

    result = CliRunner().invoke(app, ["brief", "--from", shas[1], "--repo", str(repo)])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "@e.test" not in result.stderr
    assert "cmdline" not in result.stderr
