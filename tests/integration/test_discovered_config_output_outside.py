# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A discovered reveille.toml cannot write a new file outside the repository.

A file that already exists there is refused first, as one the configuration cannot
replace; a new file reaches the outside-the-repository check alone.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _said(stderr: str) -> str:
    """Stderr as one line: Rich colours it on CI (GITHUB_ACTIONS) and may wrap it."""
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", stderr).replace("│", " ").split())


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "f").write_text("f\n", encoding="utf-8")
    subprocess.run(["git", "add", "f"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=path,
        check=True,
    )
    monkeypatch.chdir(path)
    return path


@pytest.mark.parametrize("output", ["../new.html", "{outside}/new.html"])
def test_a_new_file_outside_the_repository_is_refused(
    repo: Path, tmp_path: Path, output: str
) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    named = output.format(outside=outside.as_posix())
    (repo / "reveille.toml").write_text(f'[report]\noutput = "{named}"\n', encoding="utf-8")

    result = CliRunner().invoke(app, ["generate", "--quiet"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "outside the repository" in _said(result.stderr), result.stderr
    assert not (tmp_path / "new.html").exists()
    assert not (outside / "new.html").exists()


def test_a_new_file_inside_the_repository_is_written(repo: Path) -> None:
    """Positive control: the same configuration, with the path inside."""
    (repo / "reveille.toml").write_text('[report]\noutput = "out/new.html"\n', encoding="utf-8")
    (repo / "out").mkdir()

    result = CliRunner().invoke(app, ["generate", "--quiet"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert (repo / "out" / "new.html").is_file()


def test_output_given_on_the_command_line_writes_there(repo: Path, tmp_path: Path) -> None:
    """The refusal's remedy: `--output` names the path, and the file's is not used."""
    (repo / "reveille.toml").write_text('[report]\noutput = "../new.html"\n', encoding="utf-8")
    chosen = tmp_path / "chosen.html"

    result = CliRunner().invoke(app, ["generate", "--quiet", "--output", str(chosen)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert chosen.is_file()
    assert not (tmp_path / "new.html").exists()
