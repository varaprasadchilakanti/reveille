# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A HEAD whose commit is missing is a damaged repository, not an unborn branch.

`brief` read it as unborn: exit 1, and advice to name the branch it was already on.
"""

from __future__ import annotations

import stat
import subprocess
from collections.abc import Callable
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


_COMMANDS = [
    ["brief", "--since", "2000-01-01"],
    ["summary"],
    ["who-changed", "a.py"],
    ["changed-with", "a.py"],
    ["validate"],
    ["state"],
]


def _committed(repo: Path) -> None:
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "a.py").write_text("1", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=repo,
        check=True,
    )


def _break_loose_ref(repo: Path) -> None:
    (repo / ".git" / "refs" / "heads" / "main").write_text("not a commit ID\n", encoding="utf-8")


def _break_packed_ref(repo: Path) -> None:
    subprocess.run(["git", "pack-refs", "--all"], cwd=repo, check=True)
    (repo / ".git" / "packed-refs").write_text("zzzz refs/heads/main\n", encoding="utf-8")


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda command: command[0])
@pytest.mark.parametrize("damage", [_break_loose_ref, _break_packed_ref], ids=["loose", "packed"])
def test_a_branch_ref_git_cannot_read_is_damage_not_an_empty_repository(
    tmp_path: Path, command: list[str], damage: Callable[[Path], None]
) -> None:
    """Git says the branch is broken; "no commits yet" would send the user the wrong way."""
    repo = tmp_path / "r"
    _committed(repo)
    damage(repo)

    result = CliRunner().invoke(app, [*command, "--repo", str(repo)])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert "damaged" in result.stderr
    assert "no commits" not in result.output


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda command: command[0])
@pytest.mark.parametrize("layout", ["new", "orphan"])
def test_an_unborn_branch_is_still_no_commits(
    tmp_path: Path, command: list[str], layout: str
) -> None:
    """The positive control: the branch named by HEAD has no ref at all."""
    repo = tmp_path / "r"
    if layout == "new":
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    else:
        _committed(repo)
        subprocess.run(["git", "checkout", "-q", "--orphan", "fresh"], cwd=repo, check=True)

    result = CliRunner().invoke(app, [*command, "--repo", str(repo)])

    assert "damaged" not in result.output
    assert result.exit_code in (ExitCode.SUCCESS, ExitCode.NEGATIVE), result.output


@pytest.mark.parametrize("command", [["state"], ["summary"]], ids=lambda command: command[0])
def test_a_bare_repository_with_an_unreadable_branch_is_damaged(
    tmp_path: Path, command: list[str]
) -> None:
    """A bare repository's `state` reads HEAD without `git status`."""
    repo = tmp_path / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repo)], check=True)
    (repo / "refs" / "heads" / "main").write_text("not a commit ID\n", encoding="utf-8")

    result = CliRunner().invoke(app, [*command, "--repo", str(repo)])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert "damaged" in result.stderr
