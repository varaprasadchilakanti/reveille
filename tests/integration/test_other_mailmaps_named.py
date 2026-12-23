# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`mailmap.file` and `mailmap.blob` are not read; when Git's configuration sets one, Reveille says so."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_NOT_READ = "set in Git's configuration and not read"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    empty = tmp_path / "global"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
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


def _summary_stderr(repo: Path) -> str:
    result = CliRunner().invoke(app, ["summary", "--repo", str(repo)])
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    return " ".join(result.stderr.split())


def _config(repo: Path, *args: str) -> None:
    subprocess.run(["git", "config", *args], cwd=repo, check=True)


def test_with_neither_set_nothing_is_said(repo: Path) -> None:
    assert _NOT_READ not in _summary_stderr(repo)


@pytest.mark.parametrize(("key", "value"), [("mailmap.file", "/m"), ("mailmap.blob", "HEAD:m")])
def test_each_key_set_is_named(repo: Path, key: str, value: str) -> None:
    _config(repo, key, value)

    stderr = _summary_stderr(repo)

    assert (
        f"Warning: {key} is {_NOT_READ}: Reveille applies only the repository's .mailmap" in stderr
    )
    assert "To apply it, commit it as .mailmap." in stderr


def test_both_set_are_named_together(repo: Path) -> None:
    _config(repo, "mailmap.file", "/m")
    _config(repo, "mailmap.blob", "HEAD:m")

    assert f"mailmap.blob and mailmap.file are {_NOT_READ}" in _summary_stderr(repo)


def test_a_key_reset_to_empty_is_not_named(repo: Path) -> None:
    """Git uses the last value; an empty one sets no file."""
    _config(repo, "mailmap.file", "/m")
    _config(repo, "--add", "mailmap.file", "")

    assert _NOT_READ not in _summary_stderr(repo)


def test_a_setting_from_the_environment_is_named(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git labels these `command line:`, as it does Reveille's own empty pins."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "mailmap.file")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "/m")

    assert f"mailmap.file is {_NOT_READ}" in _summary_stderr(repo)


def test_the_warning_is_written_once_a_run(repo: Path) -> None:
    second = repo.parent / "s"
    subprocess.run(["git", "clone", "-q", str(repo), str(second)], check=True)
    for path in (repo, second):
        _config(path, "mailmap.file", "/m")

    result = CliRunner().invoke(app, ["repos", str(repo.parent)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert " ".join(result.stderr.split()).count(_NOT_READ) == 1
    assert _NOT_READ in _summary_stderr(repo), "a second run warns again"


def test_the_file_read_anyway_is_not_named(repo: Path) -> None:
    _config(repo, "mailmap.file", str(repo.resolve() / ".mailmap"))

    assert _NOT_READ not in _summary_stderr(repo)


@pytest.mark.parametrize("value", [".mailmap", "./.mailmap", "sub/../.mailmap"])
def test_a_relative_path_to_the_file_read_anyway_is_not_named(repo: Path, value: str) -> None:
    _config(repo, "mailmap.file", value)

    assert _NOT_READ not in _summary_stderr(repo)


def test_a_relative_path_to_another_file_is_named(repo: Path) -> None:
    _config(repo, "mailmap.file", "other.map")

    assert _NOT_READ in _summary_stderr(repo)


def test_the_blob_a_bare_repository_reads_anyway_is_not_named(repo: Path) -> None:
    bare = repo.parent / "b.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    _config(bare, "mailmap.blob", "HEAD:.mailmap")

    assert _NOT_READ not in _summary_stderr(bare)
    _config(bare, "mailmap.blob", "HEAD:other")
    assert _NOT_READ in _summary_stderr(bare)


def test_a_relative_file_in_a_bare_repository_is_named(repo: Path) -> None:
    bare = repo.parent / "b.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    _config(bare, "mailmap.file", ".mailmap")

    assert _NOT_READ in _summary_stderr(bare)
