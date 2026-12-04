# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Control and direction characters in a remote, a branch or an address are shown.

Names lose them when read; an address, a branch and a remote keep them, because
they name something real. Obeyed, U+202E reverses what follows on the page and
in a spreadsheet, and an escape sequence reaches a terminal that `cat`s a CSV.

C1 controls (U+0080 to U+009F) too, in a branch name in the report and a directory
name in `repos` CSV.
"""

from __future__ import annotations

import json
import os
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="a branch name holding U+202E"),
]

_RLO, _ESC = chr(0x202E), chr(0x1B)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", f"br{_RLO}x"], cwd=path, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", f"https://e.test/a{_RLO}b{_ESC}[31m.git"],
        cwd=path,
        check=True,
    )
    (path / "f").write_text("f", encoding="utf-8")
    subprocess.run(["git", "add", "f"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=E", "-c", f"user.email=e{_RLO}v@e.test", "commit", "-qm", "c"],
        cwd=path,
        check=True,
    )
    return path


def _report(repo: Path, output_format: str) -> str:
    out = repo.parent / f"r.{output_format}"
    result = CliRunner().invoke(
        app, ["generate", "-q", "-r", str(repo), "--format", output_format, "-o", str(out)]
    )
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    return out.read_text(encoding="utf-8")


class _OutsideScripts(HTMLParser):
    """Collects what a browser shows: text and attribute values, never a script's body.

    A parser, not a pattern: it ends a script where a browser does, whatever the
    case or spacing of the end tag. The vendored chart bundle holds its own bytes.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._in_script = tag == "script"
        self.parts.extend(value for _name, value in attrs if value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_script = False

    def handle_data(self, data: str) -> None:
        if not self._in_script:
            self.parts.append(data)


def _shown_text(page: str) -> str:
    parser = _OutsideScripts()
    parser.feed(page)
    parser.close()
    return "\n".join(parser.parts)


def test_the_html_report_shows_them_as_escapes(repo: Path) -> None:
    page = _report(repo, "html")
    text = _shown_text(page)
    assert "Remote:" in text and "contributor-email" in text, "positive control"

    assert _RLO not in text and _ESC not in text
    assert "https://e.test/a\\u202eb\\u001b[31m.git" in page
    assert "br\\u202ex" in page and "e\\u202ev@e.test" in page


def test_the_csv_shows_them_as_escapes(repo: Path) -> None:
    sheet = _report(repo, "csv")

    assert _RLO not in sheet and "e\\u202ev@e.test" in sheet


def test_json_keeps_the_value_exact(repo: Path) -> None:
    """JSON escapes them itself, and a reader gets the address back as it is."""
    [person] = json.loads(_report(repo, "json"))["contributors"]

    assert person["email"] == f"e{_RLO}v@e.test"


# C1 controls: the first, one inside and the last of the range.
_C1_ENDS = ("\x80", "\x85", "\x9f")


def _repo_on(path: Path, branch: str) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", branch], cwd=path, check=True)
    (path / "f").write_text("f\n", encoding="utf-8")
    subprocess.run(["git", "add", "f"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=path,
        check=True,
    )
    return path


@pytest.mark.parametrize("control", _C1_ENDS, ids=["U+0080", "U+0085", "U+009F"])
def test_a_branch_name_in_the_html_report(tmp_path: Path, control: str) -> None:
    repo = _repo_on(tmp_path / "r", f"b{control}x")
    out = tmp_path / "report.html"

    result = CliRunner().invoke(app, ["generate", "--quiet", "--repo", str(repo), "-o", str(out)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    html = out.read_text(encoding="utf-8")
    assert f"b\\u{ord(control):04x}x" in html
    assert control not in html


@pytest.mark.parametrize("control", _C1_ENDS, ids=["U+0080", "U+0085", "U+009F"])
def test_a_directory_name_in_repos_csv(tmp_path: Path, control: str) -> None:
    _repo_on(tmp_path / "ws" / f"d{control}x", "main")

    result = CliRunner().invoke(app, ["repos", str(tmp_path / "ws"), "--format", "csv"])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert f"d\\u{ord(control):04x}x," in result.stdout
    assert control not in result.stdout
