# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""An empty window suggests widening only with a commit outside it, and names exclusions by kind."""

from __future__ import annotations

import datetime
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _commit(path: Path, when: str, *extra: str, email: str = "a@e.test") -> None:
    dated = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", f"user.email={email}", "commit", "-qm", "a", *extra],
        cwd=path,
        check=True,
        env=dated,
    )


def _repository(tmp_path: Path, when: str) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=path, check=True)
    _commit(path, when)
    return path


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """One commit, by a@e.test, on 2024-05-01."""
    return _repository(tmp_path, "2024-05-01T12:00:00+00:00")


def _advice(repo: Path, *flags: str) -> str:
    result = CliRunner().invoke(app, ["summary", "--repo", str(repo), *flags])
    # A crash is exit 1 in CliRunner too; only a clean exit is an answer.
    assert isinstance(result.exception, SystemExit), result.exception
    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    return " ".join(result.stderr.split())


@pytest.mark.parametrize(
    "window",
    [("--since", "2024-01-01"), ("--since", "2024-05-01"), ("--until", "2024-05-01")],
    ids=["well inside", "on the first day", "on the last day"],
)
def test_with_every_commit_inside_the_window_widening_is_not_suggested(
    repo: Path, window: tuple[str, str]
) -> None:
    advice = _advice(repo, *window, "--exclude-author", "a@e.test")

    assert "widening" not in advice
    assert "Try removing an author exclusion." in advice


@pytest.mark.parametrize(
    "window",
    [("--since", "2024-05-02"), ("--until", "2024-04-30")],
    ids=["commit before the window", "commit after the window"],
)
def test_with_a_commit_outside_the_window_widening_is_suggested(
    repo: Path, window: tuple[str, str]
) -> None:
    assert "Try widening the date range." in _advice(repo, *window)


def test_a_commit_outside_the_window_but_only_in_an_excluded_path_is_not_counted(
    repo: Path,
) -> None:
    advice = _advice(repo, "--since", "2024-05-02", "--exclude-path", "a.txt")

    assert "widening" not in advice
    assert "Try removing a path exclusion." in advice


def test_an_exclusion_from_the_configuration_file_is_not_named_as_an_option(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / "reveille.toml").write_text(
        '[filters]\nexclude_authors = ["a@e.test"]\n', encoding="utf-8"
    )
    monkeypatch.chdir(repo)

    result = CliRunner().invoke(app, ["generate", "-q", "-o", "r.html"])

    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    assert "Try removing an author exclusion." in result.stderr
    assert "--exclude-author" not in result.stderr


def test_a_commit_at_midnight_on_the_first_day_is_inside_the_window(tmp_path: Path) -> None:
    repo = _repository(tmp_path, "2024-05-01T00:00:00+00:00")

    advice = _advice(repo, "--since", "2024-05-01", "--exclude-author", "a@e.test")

    assert "widening" not in advice


def test_an_empty_commit_outside_the_window_is_found_with_a_path_excluded(repo: Path) -> None:
    _commit(repo, "2023-01-01T12:00:00+00:00", "--allow-empty")

    advice = _advice(repo, "--since", "2024-01-01", "--exclude-path", "a.txt")

    assert "Try widening the date range or removing a path exclusion." in advice


def test_a_window_from_the_first_day_of_the_calendar_suggests_no_widening(repo: Path) -> None:
    advice = _advice(repo, "--since", "0001-01-01", "--exclude-author", "a@e.test")

    assert "widening" not in advice


def test_the_path_asked_about_limits_the_commits_outside(repo: Path) -> None:
    from reveille.adapters.git_reader import GitReader
    from reveille.exceptions import EmptyRepositoryError

    since = datetime.date(2024, 6, 1)
    with pytest.raises(EmptyRepositoryError) as other:
        GitReader(repo).read_commits(None, since, None, [], path="b.txt")
    with pytest.raises(EmptyRepositoryError) as same:
        GitReader(repo).read_commits(None, since, None, [], path="a.txt")

    assert "widening" not in str(other.value)
    assert "Try widening the date range." in str(same.value)


def test_an_empty_commit_inside_the_window_suggests_no_widening(repo: Path) -> None:
    _commit(repo, "2024-05-02T12:00:00+00:00", "--allow-empty", email="b@e.test")

    advice = _advice(
        repo, "--since", "2024-01-01", "--exclude-path", "a.txt", "--exclude-author", "b@e.test"
    )

    assert "widening" not in advice
    assert "removing an author exclusion or removing a path exclusion" in advice
