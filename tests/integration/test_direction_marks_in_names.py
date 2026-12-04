# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""What each format does with the marks U+200E, U+200F and U+061C in a name.

JSON keeps them, as data. HTML, CSV and text show each as an escape, as they show
every direction control, since one obeyed can reorder what follows it.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_NAME = "A" + chr(0x200E) + "b" + chr(0x200F) + "c" + chr(0x061C) + "d"
_SHOWN = "A\\u200eb\\u200fc\\u061cd"
_MARKS = (chr(0x200E), chr(0x200F), chr(0x061C))


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("marks") / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "f").write_text("f\n", encoding="utf-8")
    subprocess.run(["git", "add", "f"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", f"user.name={_NAME}", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=path,
        check=True,
    )
    return path


def _generate(repo: Path, tmp_path: Path, output_format: str) -> str:
    out = tmp_path / f"report.{output_format}"
    result = CliRunner().invoke(
        app,
        ["generate", "--quiet", "--repo", str(repo), "--format", output_format, "-o", str(out)],
    )
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    return out.read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("output_format", ["html", "csv"])
def test_html_and_csv_show_each_mark_as_an_escape(
    repo: Path, tmp_path: Path, output_format: str
) -> None:
    text = _generate(repo, tmp_path, output_format)

    assert _SHOWN in text
    assert not any(mark in text for mark in _MARKS)


def test_json_keeps_the_marks(repo: Path, tmp_path: Path) -> None:
    names = [c["name"] for c in json.loads(_generate(repo, tmp_path, "json"))["contributors"]]

    assert names == [_NAME]


def test_text_output_shows_each_mark_as_an_escape(repo: Path) -> None:
    result = CliRunner().invoke(app, ["who-changed", "f", "--repo", str(repo)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert f"Authors: {_SHOWN}." in result.stdout
    assert not any(mark in result.stdout for mark in _MARKS)
