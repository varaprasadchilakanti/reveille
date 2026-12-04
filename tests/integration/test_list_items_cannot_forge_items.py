# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A name or path holding a list's own punctuation is shown quoted in text output.

Text output joins names, paths, tags and areas with `, ` and ends a list with
`and N more` and a full stop. An item holding `, `, ` and ` or `. ` read as
several items, or as the end of the list. Such an item is now quoted, as Python
writes a string.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _git(repo: Path, *args: str, name: str = "Alice", email: str = "a@e.test") -> None:
    subprocess.run(
        ["git", "-c", f"user.name={name}", "-c", f"user.email={email}", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("1", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "one")
    _git(tmp_path, "update-ref", "refs/tags/v1", "HEAD")
    (tmp_path / "a.txt").write_text("2", encoding="utf-8")
    _git(tmp_path, "commit", "-qam", "two", name="Bob, Carol, Dave", email="b@e.test")
    return tmp_path


def _run(repo: Path, *args: str) -> str:
    result = CliRunner().invoke(app, [*args, "--repo", str(repo)])
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    return result.stdout


def test_an_author_name_with_a_comma_is_one_item(repo: Path) -> None:
    out = _run(repo, "who-changed", "a.txt")

    assert "Authors: Alice, 'Bob, Carol, Dave'." in out, out


@pytest.mark.parametrize(
    "name",
    [
        "x, y.txt",
        "p and 3 more.txt",
        "end. Next.txt",
        pytest.param(
            "ends.",
            marks=pytest.mark.skipif(os.name == "nt", reason="Windows drops a trailing dot"),
        ),
        "'opens",
        "and 3 more",
        "a; b",
    ],
)
def test_a_file_name_with_list_punctuation_is_one_item(repo: Path, name: str) -> None:
    (repo / name).write_text("u", encoding="utf-8")

    out = _run(repo, "state")

    assert f"Untracked: {name!r}." in out, out


def test_a_tag_an_area_and_a_file_type_with_a_comma_are_one_item(repo: Path) -> None:
    (repo / "docs, more").mkdir()
    (repo / "docs, more" / "d.x,y").write_text("d", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "three")
    _git(repo, "update-ref", "refs/tags/v2,v3", "HEAD")

    out = _run(repo, "brief", "--from", "v1")

    assert "Tags in the range: 'v2,v3'." in out, out
    assert "'docs, more' 1" in out, out
    assert "File changes by type: .txt 1, '.x,y' 1." in out, out


def test_an_area_active_again_with_a_comma_is_one_item(tmp_path: Path) -> None:
    def commit(message: str, date: str) -> None:
        _git(tmp_path, "add", "-A")
        subprocess.run(
            ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", message],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
        )

    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a, b").mkdir()
    (tmp_path / "a, b" / "f").write_text("1", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    commit("one", "2020-01-01T00:00:00Z")
    (tmp_path / "z").write_text("1", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    commit("two", "2020-02-01T00:00:00Z")
    (tmp_path / "a, b" / "f").write_text("2", encoding="utf-8")
    commit("three", "2020-07-01T00:00:00Z")

    out = _run(tmp_path, "brief", "--from", "HEAD~1")

    assert "'a, b'." in out, out


def test_a_repeated_name_shows_a_quoted_address(repo: Path) -> None:
    (repo / "a.txt").write_text("3", encoding="utf-8")
    _git(repo, "commit", "-qam", "three", name="Alice", email="x, y@e.test")

    out = _run(repo, "who-changed", "a.txt")

    assert "Alice <a@e.test>" in out, out
    assert "Alice <'x, y@e.test'>" in out, out
