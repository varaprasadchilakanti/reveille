# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0
"""The default report sits in the working tree; a note says when Git would not ignore it."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.adapters.git_reader import GitReader
from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_NOTE = "Git does not ignore it, so `git add -A` would commit it"


def _git(cwd: Path, *args: str) -> None:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args],
        cwd=cwd,
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # A global `core.excludesFile` would answer for the person running the tests.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    path = tmp_path / "r"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-qm", "c")
    return path


def _generate(*args: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["generate", "-q", *args])
    return result.exit_code, " ".join(result.stderr.split())


@pytest.mark.parametrize("output_format", ["html", "json", "csv"])
def test_a_default_report_git_would_commit_is_named(repo: Path, output_format: str) -> None:
    code, stderr = _generate("--repo", str(repo), "--format", output_format)

    assert code == ExitCode.SUCCESS, stderr
    assert f"'reveille-report.{output_format}' is in the repository's working tree" in stderr
    assert _NOTE in stderr


@pytest.mark.parametrize("rule", ["reveille-report.html", "*.html", "/reveille-*"])
def test_an_ignored_report_is_not(repo: Path, rule: str) -> None:
    (repo / ".gitignore").write_text(f"{rule}\n", encoding="utf-8")

    code, stderr = _generate("--repo", str(repo))

    assert code == ExitCode.SUCCESS, stderr
    assert (repo / "reveille-report.html").is_file(), "positive control: it was written"
    assert _NOTE not in stderr


def test_an_ignore_rule_in_info_exclude_counts(repo: Path) -> None:
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text("reveille-report.html\n", encoding="utf-8")

    code, stderr = _generate("--repo", str(repo))

    assert code == ExitCode.SUCCESS, stderr
    assert _NOTE not in stderr


def test_a_path_the_person_chose_gets_no_note(repo: Path) -> None:
    code, stderr = _generate("--repo", str(repo), "-o", str(repo / "mine.html"))

    assert code == ExitCode.SUCCESS, stderr
    assert (repo / "mine.html").is_file()
    assert _NOTE not in stderr


def test_stdout_gets_no_note(repo: Path) -> None:
    code, stderr = _generate("--repo", str(repo), "--format", "json", "-o", "-")

    assert code == ExitCode.SUCCESS, stderr
    assert _NOTE not in stderr


def test_no_answer_from_git_gives_no_note(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A FIFO where Git reads ignore rules stops it at the deadline: no answer, no note."""
    monkeypatch.setattr(GitReader, "ignores", lambda _self, _relative: None)

    code, stderr = _generate("--repo", str(repo))

    assert code == ExitCode.SUCCESS, stderr
    assert _NOTE not in stderr
