# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A refusal of `reveille init` the user guide names exits 2, says why and writes nothing.

A path ending in `/` and `--mailmap` with `-o -` are in
`test_output_spelt_as_a_directory.py`; an existing file without `--force` is in
`tests/e2e/test_cli.py`.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "r"
    (path / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    monkeypatch.chdir(path)
    return path


def _files(root: Path) -> set[Path]:
    return {p for p in root.rglob("*") if ".git" not in p.parts}


def _said(stderr: str) -> str:
    """Stderr as one line: Rich colours it on CI (GITHUB_ACTIONS) and may wrap it."""
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", stderr).replace("│", " ").split())


@pytest.mark.parametrize(
    ("cwd", "args", "because"),
    [
        pytest.param("sub", [], "is not a Git repository root", id="not-the-repository-root"),
        pytest.param(
            "sub",
            ["-o", "{root}/x.toml"],
            "is not a Git repository root",
            id="not-the-root-even-with-output",
        ),
        pytest.param(".", ["-o", "nope/x.toml"], "does not exist", id="parent-directory-missing"),
    ],
)
def test_a_refusal_exits_2_says_why_and_writes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, cwd: str, args: list[str], because: str
) -> None:
    before = _files(repo.parent)
    monkeypatch.chdir(repo / cwd)

    result = CliRunner().invoke(app, ["init", *(a.format(root=repo) for a in args)])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert because in _said(result.stderr), result.stderr
    assert _files(repo.parent) == before


@pytest.mark.parametrize("force", [[], ["--force"]], ids=["", "with-force"])
def test_a_symbolic_link_is_not_written_through(repo: Path, force: list[str]) -> None:
    (repo / "link.toml").symlink_to(repo.parent / "target.toml")
    before = _files(repo.parent)

    result = CliRunner().invoke(app, ["init", "-o", "link.toml", *force])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert "symbolic link" in _said(result.stderr), result.stderr
    assert _files(repo.parent) == before


def test_init_at_the_root_succeeds(repo: Path) -> None:
    """Positive control: the same fixture, with nothing refused."""
    result = CliRunner().invoke(app, ["init"])

    assert result.exit_code == ExitCode.SUCCESS, result.output
    assert (repo / "reveille.toml").is_file()


def test_a_mailmap_link_is_not_written_through(repo: Path) -> None:
    """Checked before anything is written, so reveille.toml is not written either."""
    (repo / ".mailmap").symlink_to(repo.parent / "target")
    before = _files(repo.parent)

    result = CliRunner().invoke(app, ["init", "--mailmap"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert "symbolic link" in _said(result.stderr), result.stderr
    assert _files(repo.parent) == before
