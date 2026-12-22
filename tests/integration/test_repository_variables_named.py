# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A variable that points Git at another repository is named when it makes this one unreadable."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "a").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "a"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "a"],
        cwd=path,
        check=True,
    )
    return path


def _summary(repo: Path) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["summary", "--repo", str(repo)], catch_exceptions=False)
    return result.exit_code, " ".join(result.stderr.split())


def test_a_common_dir_set_elsewhere_is_named(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _summary(repo)[0] == ExitCode.SUCCESS  # positive control: the repository is healthy
    monkeypatch.setenv("GIT_COMMON_DIR", str(tmp_path / "nowhere"))

    code, stderr = _summary(repo)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert (
        "GIT_COMMON_DIR is set in the environment, which can cause this: unset it and run again."
        in stderr
    ), stderr


def test_two_variables_are_both_named(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_COMMON_DIR", str(tmp_path / "nowhere"))
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(tmp_path / "nowhere"))

    code, stderr = _summary(repo)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert (
        "GIT_COMMON_DIR and GIT_OBJECT_DIRECTORY are set in the environment, which can cause "
        "this: unset them" in stderr
    ), stderr


def test_with_no_variable_set_none_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)
    plain = tmp_path / "plain"
    plain.mkdir()

    code, stderr = _summary(plain)

    assert code == ExitCode.CANNOT_RUN, stderr
    assert "is not a valid Git repository" in stderr
    assert "set in the environment" not in stderr


def test_git_dir_from_a_subdirectory_is_named_and_the_index_file_is_not(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A set variable stops the search up from a subdirectory; the index file never does this."""
    (repo / "sub").mkdir()
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nowhere"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "index"))

    code, stderr = _summary(repo / "sub")

    assert code == ExitCode.CANNOT_RUN, stderr
    assert "GIT_DIR is set in the environment, which can cause this: unset it" in stderr, stderr
    assert "GIT_INDEX_FILE" not in stderr
