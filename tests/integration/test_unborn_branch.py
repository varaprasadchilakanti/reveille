# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A new orphan branch has no commits; the repository's other branches do.

"Contains no commits" said the repository was empty. Exit 1 is kept, since
the branch read has none; the message names a branch that has some.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_COMMANDS = [["summary"], ["brief"], ["who-changed", "a.txt"], ["generate", "-q"], ["validate"]]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args], cwd=repo, check=True
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    (path / "a.txt").write_text("a", encoding="utf-8")
    _git(path, "add", "a.txt")
    _git(path, "commit", "-qm", "a")
    _git(path, "checkout", "-q", "--orphan", "fresh")
    return path


def _run(repo: Path, command: list[str], tmp_path: Path) -> tuple[int, str]:
    out = ["-o", str(tmp_path / "r.html")] if command[0] == "generate" else []
    result = CliRunner().invoke(app, [*command, "--repo", str(repo), *out])
    return result.exit_code, " ".join(result.stderr.split())


def _next_step(command: list[str], name: str) -> str:
    """`validate` has no --branch, so it names a command that has one."""
    if command[0] == "validate":
        return f"`reveille summary --branch {name}` reads that one."
    return f"Name one, for example --branch {name}."


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda c: c[0])
def test_an_orphan_branch_names_a_branch_with_commits(
    repo: Path, tmp_path: Path, command: list[str]
) -> None:
    code, stderr = _run(repo, command, tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert (
        "The current branch 'fresh' has no commits yet; other branches do. "
        + _next_step(command, "main")
        in stderr
    )
    assert "contains no commits" not in stderr


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda c: c[0])
def test_with_no_other_branch_it_names_a_tag_with_commits(
    repo: Path, tmp_path: Path, command: list[str]
) -> None:
    """A repository whose commits only a tag holds is not empty, as `repos` says."""
    _git(repo, "-c", "tag.gpgSign=false", "tag", "v1", "main")
    _git(repo, "branch", "-q", "-D", "main")

    code, stderr = _run(repo, command, tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert (
        "The current branch 'fresh' has no commits yet; tags do. " + _next_step(command, "v1")
        in stderr
    )
    assert "contains no commits" not in stderr


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda c: c[0])
def test_a_repository_with_no_branch_still_contains_no_commits(
    tmp_path: Path, command: list[str]
) -> None:
    """Control: with nothing committed anywhere, the repository is empty."""
    empty = tmp_path / "e"
    empty.mkdir()
    _git(empty, "init", "-q", "-b", "main")

    code, stderr = _run(empty, command, tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert "contains no commits" in stderr


def test_the_branch_it_names_is_read(repo: Path, tmp_path: Path) -> None:
    code, stderr = _run(repo, ["summary", "--branch", "main"], tmp_path)

    assert code == ExitCode.SUCCESS, stderr


def test_the_tag_it_names_is_read(repo: Path, tmp_path: Path) -> None:
    _git(repo, "-c", "tag.gpgSign=false", "tag", "v1", "main")
    _git(repo, "branch", "-q", "-D", "main")

    code, stderr = _run(repo, ["summary", "--branch", "v1"], tmp_path)

    assert code == ExitCode.SUCCESS, stderr


@pytest.mark.parametrize("command", _COMMANDS, ids=lambda c: c[0])
def test_a_tag_on_no_commit_is_not_named(repo: Path, tmp_path: Path, command: list[str]) -> None:
    """A tag naming a tree holds no commit, so `--branch` could not read it."""
    _git(repo, "-c", "tag.gpgSign=false", "tag", "tree", "main^{tree}")
    _git(repo, "branch", "-q", "-D", "main")

    code, stderr = _run(repo, command, tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert "contains no commits" in stderr, stderr


def test_a_tag_whose_name_holds_a_line_separator_is_named_whole(repo: Path, tmp_path: Path) -> None:
    """Git ends each ref with a line feed; U+2028 inside a name ends nothing."""
    _git(repo, "-c", "tag.gpgSign=false", "tag", f"v{chr(0x2028)}1", "main")
    _git(repo, "branch", "-q", "-D", "main")

    code, stderr = _run(repo, ["summary"], tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert "for example --branch $'v\\xe2\\x80\\xa81'." in stderr, stderr


def test_a_tag_of_a_tag_of_a_commit_is_named(repo: Path, tmp_path: Path) -> None:
    """Git peels an annotated tag to the object at the end of its chain."""
    _git(repo, "-c", "tag.gpgSign=false", "tag", "-a", "-m", "inner", "inner", "main")
    _git(repo, "-c", "tag.gpgSign=false", "tag", "-a", "-m", "outer", "outer", "inner")
    _git(repo, "tag", "-d", "inner")
    _git(repo, "branch", "-q", "-D", "main")

    code, stderr = _run(repo, ["summary"], tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert "for example --branch outer." in stderr, stderr
    assert _run(repo, ["summary", "--branch", "outer"], tmp_path)[0] == ExitCode.SUCCESS


@pytest.mark.parametrize("start", [["--from", "main"], ["--since", "2000-01-01"]], ids=str)
def test_brief_from_a_point_names_a_branch_with_commits(
    repo: Path, tmp_path: Path, start: list[str]
) -> None:
    """A start point does not change why nothing is counted: the branch read has no commits."""
    code, stderr = _run(repo, ["brief", *start], tmp_path)

    assert code == ExitCode.NEGATIVE, stderr
    assert "The current branch 'fresh' has no commits yet; other branches do." in stderr
    assert "No commits since" not in stderr


def test_brief_from_a_revision_that_names_nothing_cannot_run(repo: Path, tmp_path: Path) -> None:
    """The start point is checked first: a typo is exit 2, not a negative answer."""
    code, stderr = _run(repo, ["brief", "--from", "nosuch"], tmp_path)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert "'nosuch' does not name a commit" in stderr
