# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""With GIT_CONFIG set, `git config` reads that file alone, so Reveille refuses to read."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_REFUSED = "GIT_CONFIG is set in the environment; unset it and run again"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args], cwd=cwd, check=True
    )


@pytest.fixture
def worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A linked worktree whose own config marks a promisor remote."""
    monkeypatch.delenv("GIT_CONFIG", raising=False)
    main = tmp_path / "r"
    main.mkdir()
    _git(main, "init", "-q", "-b", "main")
    (main / "a").write_text("a", encoding="utf-8")
    _git(main, "add", "a")
    _git(main, "commit", "-qm", "a")
    _git(main, "worktree", "add", "-q", "-b", "w", str(tmp_path / "wt"))
    _git(main, "config", "extensions.worktreeConfig", "true")
    _git(tmp_path / "wt", "config", "--worktree", "remote.origin.promisor", "true")
    return tmp_path / "wt"


def _run(*args: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, list(args))
    return result.exit_code, " ".join((result.stdout + result.stderr).split())


def _summary(repo: Path) -> tuple[int, str]:
    return _run("summary", "--repo", str(repo))


def test_without_it_the_worktree_is_refused_as_a_partial_clone(worktree: Path) -> None:
    code, stderr = _summary(worktree)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert "is a partial clone" in stderr


@pytest.mark.parametrize("value", [os.devnull, ""], ids=["a file", "empty"])
def test_with_it_set_reveille_refuses_and_names_it(
    worktree: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("GIT_CONFIG", value)

    code, stderr = _summary(worktree)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert _REFUSED in stderr


def test_with_it_set_the_repository_is_not_blamed_for_its_working_tree(
    worktree: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other.gitconfig"
    other.write_text(f"[core]\n\tworktree = {tmp_path.as_posix()}\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG", str(other))
    monkeypatch.setenv("GIT_WORK_TREE", str(worktree))

    code, stderr = _summary(worktree)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert _REFUSED in stderr
    assert "core.worktree" not in stderr


def test_with_it_set_a_repos_row_says_what_to_do(
    worktree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CONFIG", "")

    code, output = _run("repos", str(worktree.parent), "--format", "csv")

    assert code == ExitCode.CANNOT_RUN, output
    assert "unset it and run again" in output
