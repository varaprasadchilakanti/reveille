# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""When no commit in the window changed a path, `who-changed` names commits of that path only.

Each reason is counted on the path's own history: an author excluded who never
touched the path, or whose commits are outside the window, is not given as one.
"""

from __future__ import annotations

import datetime
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_LATER = (datetime.date.today() + datetime.timedelta(days=400)).isoformat()


def _git(repo: Path, *args: str, email: str = "a@e.test", day: str | None = None) -> None:
    when = {} if day is None else {"GIT_AUTHOR_DATE": day, "GIT_COMMITTER_DATE": day}
    subprocess.run(
        ["git", "-c", "user.name=N", "-c", f"user.email={email}", *args],
        cwd=repo,
        check=True,
        env={**os.environ, **when},
    )


def _commit(repo: Path, name: str, email: str, day: str | None = None) -> None:
    (repo / name).write_text(f"{name} {email} {day}", encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-qm", name, email=email, day=day)


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("reasons") / "r"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    _commit(path, "future.txt", "a@e.test", f"{_LATER}T12:00:00Z")
    _commit(path, "future.txt", "a@e.test", f"{_LATER}T13:00:00Z")
    _commit(path, "old.txt", "b@e.test", "2025-01-01T12:00:00Z")
    _commit(path, "theirs.txt", "b@e.test")
    _commit(path, "mine.txt", "a@e.test")
    _commit(path, "both.txt", "b@e.test")
    _commit(path, "both.txt", "a@e.test", f"{_LATER}T12:00:00Z")
    return path


def _who(repo: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["who-changed", *args, "--repo", str(repo)])
    return result.exit_code, " ".join(result.stderr.split())


def test_commits_dated_after_today_are_counted_with_the_remedy(repo: Path) -> None:
    code, stderr = _who(repo, "future.txt")

    assert code == ExitCode.NEGATIVE, stderr
    today = datetime.date.today().isoformat()
    assert (
        f"changed 'future.txt'; 2 commits dated after {today} did; --until with a later date "
        "counts them." in stderr
    )


def test_the_remedy_given_answers(repo: Path) -> None:
    code, _ = _who(repo, "future.txt", "--until", _LATER)

    assert code == ExitCode.SUCCESS


def test_an_excluded_author_of_the_path_is_counted(repo: Path) -> None:
    code, stderr = _who(repo, "theirs.txt", "--exclude-author", "b@e.test")

    assert code == ExitCode.NEGATIVE, stderr
    assert "changed 'theirs.txt'; commits by an excluded author did." in stderr


def test_both_reasons_are_given(repo: Path) -> None:
    code, stderr = _who(repo, "both.txt", "--exclude-author", "b@e.test")

    assert code == ExitCode.NEGATIVE, stderr
    today = datetime.date.today().isoformat()
    assert (
        f"changed 'both.txt'; 1 commit dated after {today} did; --until with a later date "
        "counts it; commits by an excluded author did." in stderr
    )


@pytest.mark.parametrize(
    "args",
    [
        [
            "mine.txt",
            "--since",
            "2026-01-01",
            "--until",
            "2026-01-02",
            "--exclude-author",
            "b@e.test",
        ],
        ["old.txt", "--since", "2026-01-01", "--exclude-author", "b@e.test"],
    ],
    ids=["never touched the path", "outside the window"],
)
def test_an_excluded_author_is_not_a_reason_when_dropping_it_would_not_help(
    repo: Path, args: list[str]
) -> None:
    code, stderr = _who(repo, *args)

    assert code == ExitCode.NEGATIVE, stderr
    assert "excluded author" not in stderr


def test_a_file_on_disk_only_on_another_branch_gets_no_reason(
    repo: Path,
) -> None:
    _git(repo, "branch", "-f", "other", "HEAD~6")

    code, stderr = _who(repo, "mine.txt", "--branch", "other")

    assert code == ExitCode.NEGATIVE, stderr
    assert "No commit in the analysis window changed 'mine.txt'." in stderr


def test_a_path_only_a_merged_side_branch_had_is_not_called_a_typo(tmp_path: Path) -> None:
    repo = tmp_path / "s"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, "base.txt", "a@e.test", "2025-01-01T12:00:00Z")
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, "tmp.txt", "a@e.test", "2025-01-02T12:00:00Z")
    _git(repo, "rm", "-q", "tmp.txt")
    _git(repo, "commit", "-qm", "rm", day="2025-01-03T12:00:00Z")
    _git(repo, "switch", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side", day="2025-01-04T12:00:00Z")

    code, stderr = _who(repo, "tmp.txt", "--since", "2026-01-01")

    assert code == ExitCode.NEGATIVE, stderr
    assert "check the path" not in stderr
    assert "commits outside the window or the filters did" in stderr
