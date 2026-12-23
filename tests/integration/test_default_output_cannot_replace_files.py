# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""The default report path does not replace a file that is not a Reveille report.

The default is `reveille-report.html` at the top of the working tree, a name a
repository can hold for its own file, committed or not. A path given in full
still replaces it.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_OWN = "<p>the repository's own page</p>\n"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "a")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize("tracked", [True, False])
@pytest.mark.parametrize(
    ("output_format", "name"), [("html", "html"), ("json", "json"), ("csv", "csv")]
)
def test_the_default_path_does_not_replace_a_file_that_is_not_a_report(
    repo: Path, tracked: bool, output_format: str, name: str
) -> None:
    own = repo / f"reveille-report.{name}"
    own.write_text(_OWN, encoding="utf-8")
    if tracked:
        _git(repo, "add", own.name)
        _git(repo, "commit", "-qm", "own page")

    result = CliRunner().invoke(app, ["generate", "--quiet", "--format", output_format])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "not a Reveille report" in result.stderr, result.stderr
    assert own.read_text(encoding="utf-8") == _OWN


def test_the_default_path_replaces_an_earlier_report(repo: Path) -> None:
    """Positive control: the check passes the file Reveille wrote."""
    first = CliRunner().invoke(app, ["generate", "--quiet"])
    assert first.exit_code == ExitCode.SUCCESS, first.stderr

    again = CliRunner().invoke(app, ["generate", "--quiet"])

    assert again.exit_code == ExitCode.SUCCESS, again.stderr


def test_a_path_given_in_full_replaces_the_file(repo: Path) -> None:
    own = repo / "reveille-report.html"
    own.write_text(_OWN, encoding="utf-8")

    result = CliRunner().invoke(app, ["generate", "--quiet", "-o", str(own)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert own.read_text(encoding="utf-8") != _OWN


@pytest.mark.parametrize("given", ["reveille-report.html", "./reveille-report.html"])
def test_the_default_name_given_as_output_is_the_default(repo: Path, given: str) -> None:
    """The CLI reads `--output reveille-report.html` as the default; a full path replaces."""
    own = repo / "reveille-report.html"
    own.write_text(_OWN, encoding="utf-8")

    result = CliRunner().invoke(app, ["generate", "--quiet", "-o", given])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert own.read_text(encoding="utf-8") == _OWN


def test_the_command_the_refusal_suggests_replaces_the_file(repo: Path) -> None:
    own = repo / "reveille-report.html"
    own.write_text(_OWN, encoding="utf-8")
    refused = CliRunner().invoke(app, ["generate", "--quiet"])
    suggested = refused.stderr.split("or with ", 1)[1].removesuffix(" to replace it.\n")

    result = CliRunner().invoke(app, ["generate", "--quiet", "--output", *shlex.split(suggested)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert own.read_text(encoding="utf-8") != _OWN


def test_a_link_at_the_default_path_is_refused_without_naming_its_target(repo: Path) -> None:
    """`--output` with the target would replace a file the refusal did not name."""
    target = repo.parent / "own.txt"
    target.write_text(_OWN, encoding="utf-8")
    (repo / "reveille-report.html").symlink_to(target)

    result = CliRunner().invoke(app, ["generate", "--quiet"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "symbolic link" in result.stderr, result.stderr
    assert str(target) not in result.stderr
    assert target.read_text(encoding="utf-8") == _OWN


def test_a_link_given_as_the_output_is_not_written_through(repo: Path) -> None:
    """ADR 0037: a write to a link would land on its target, a file the person did not name."""
    target = repo.parent / "own.txt"
    target.write_text(_OWN, encoding="utf-8")
    (repo / "out.html").symlink_to(target)

    result = CliRunner().invoke(app, ["generate", "--quiet", "--output", "out.html"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    # Refused before the history is read, not after the report is built.
    assert "is a symbolic link, and the write would replace" in result.stderr, result.stderr
    assert "outside the repository" not in result.stderr
    assert target.read_text(encoding="utf-8") == _OWN


def test_a_configuration_file_that_sets_only_the_format_keeps_the_default(repo: Path) -> None:
    own = repo / "reveille-report.json"
    own.write_text(_OWN, encoding="utf-8")
    (repo / "reveille.toml").write_text('[report]\nformat = "json"\n', encoding="utf-8")

    result = CliRunner().invoke(app, ["generate", "--quiet"])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert own.read_text(encoding="utf-8") == _OWN


def test_a_path_a_named_configuration_file_sets_is_chosen(repo: Path) -> None:
    """`--config` is typed like `--output`, so its path replaces the file."""
    own = repo / "reveille-report.html"
    own.write_text(_OWN, encoding="utf-8")
    config = repo.parent / "chosen.toml"
    config.write_text('[report]\noutput = "reveille-report.html"\n', encoding="utf-8")

    result = CliRunner().invoke(app, ["generate", "--quiet", "--config", str(config)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert own.read_text(encoding="utf-8") != _OWN


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (
            "reveille-report.json",
            '{\n  "schema_version": "1",\n  "metadata": {\n    "name": "r"',
        ),
        # 0.7.0 wrote JSON with no schema version.
        (
            "reveille-report.json",
            '{\n  "metadata": {\n    "name": "r",\n    "unique_contributors": 1',
        ),
        # The marker follows the title, which `--title` sets at any length.
        (
            "reveille-report.html",
            "<!DOCTYPE html>\n<title>" + "x" * 8000 + " — Reveille Report</title>",
        ),
    ],
)
@pytest.mark.parametrize("line_end", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_an_earlier_report_is_replaced(repo: Path, name: str, text: str, line_end: str) -> None:
    """Before 0.10.0, JSON was written with the platform's line ends, CRLF on Windows."""
    (repo / name).write_bytes(text.replace("\n", line_end).encode("utf-8"))
    output_format = name.rsplit(".", 1)[1]

    result = CliRunner().invoke(app, ["generate", "--quiet", "--format", output_format])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
