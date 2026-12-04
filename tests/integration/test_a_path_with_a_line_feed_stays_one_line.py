# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A line feed in a path is shown as `\\x0a`, so a message stays one line.

A directory name may hold a line feed. Printed as is, it ends the message and
starts a line that reads as Reveille's own.
"""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, _EscapingFormatter, app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="Windows names cannot hold a line feed"),
]

_FORGED = "\nFAKE: a line Reveille did not write"


def _repo(tmp_path: Path, *, commit: bool) -> Path:
    repo = tmp_path / f"r{_FORGED}"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    if commit:
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=A",
                "-c",
                "user.email=a@e.test",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "a",
            ],
            cwd=repo,
            check=True,
        )
    return repo


def test_validate_says_valid_in_one_line(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["validate", "--repo", str(_repo(tmp_path, commit=True))])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert result.stdout.count("\n") == 1, result.stdout
    assert "\\x0aFAKE" in result.stdout


def test_an_error_naming_the_path_is_one_line(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["validate", "--repo", str(_repo(tmp_path, commit=False))])

    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    assert result.stderr.count("\n") == 1, result.stderr
    assert "\\x0aFAKE" in result.stderr


def test_the_written_report_path_is_one_line(tmp_path: Path) -> None:
    repo = _repo(tmp_path, commit=True)

    result = CliRunner().invoke(app, ["generate", "--repo", str(repo), "-q"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert result.stdout.count("\n") == 1, result.stdout
    assert "\\x0aFAKE" in result.stdout


def test_init_names_what_it_wrote_in_one_line_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(_repo(tmp_path, commit=True))

    result = CliRunner().invoke(app, ["init", "--mailmap"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert result.stdout.count("\n") == 2, result.stdout
    assert result.stdout.count("\\x0aFAKE") == 2, result.stdout


def test_verbose_lines_show_the_path_in_one_line(tmp_path: Path) -> None:
    repo = _repo(tmp_path, commit=True)

    result = CliRunner().invoke(app, ["generate", "--repo", str(repo), "-q", "--verbose"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert "\\x0aFAKE" in result.stderr, result.stderr
    assert not any(line.startswith("FAKE") for line in result.stderr.splitlines()), result.stderr


@pytest.mark.parametrize(
    "toml", ['[report]\nsince = "notadate"\n', '[report]\noutput = "/elsewhere/r.html"\n']
)
def test_a_configuration_error_is_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, toml: str
) -> None:
    """These two read as two lines before a line feed was escaped in every error."""
    repo = _repo(tmp_path, commit=True)
    (repo / "reveille.toml").write_text(toml, encoding="utf-8")
    monkeypatch.chdir(repo)

    result = CliRunner().invoke(app, ["generate", "-q"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    errors = [line for line in result.stderr.splitlines() if "rror" in line]
    assert len(errors) == 1, result.stderr
    assert ".." not in errors[0], errors[0]


@pytest.mark.parametrize("level", [logging.WARNING, logging.DEBUG])
def test_a_log_line_shows_a_line_feed_in_its_message_as_an_escape(level: int) -> None:
    record = logging.makeLogRecord(
        {
            "levelno": level,
            "levelname": logging.getLevelName(level),
            "msg": "at %s",
            "args": (_FORGED,),
        }
    )

    shown = _EscapingFormatter("%(levelname)s %(message)s").format(record)

    assert "\n" not in shown, shown
    assert "\\x0aFAKE" in shown
