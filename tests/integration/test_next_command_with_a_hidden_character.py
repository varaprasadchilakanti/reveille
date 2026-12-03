# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A suggested command naming a tag with a character text output escapes runs as shown.

Text output shows U+2028, a direction mark or a control character as `\\u2028`
and the like. Inside plain single quotes a shell keeps those six characters, so
the command named another tag. Such a word is now quoted `$'...'`, where bash
reads `\\u2028` as the character.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash"),
]


def _words(command: str) -> list[str]:
    """Split `command` as bash does."""
    out = subprocess.run(
        [shutil.which("bash") or "bash", "-c", f"printf '%s\\0' {command}"],
        capture_output=True,
        check=True,
    ).stdout
    return out.decode("utf-8", "surrogateescape").split("\0")[:-1]


@pytest.mark.parametrize("tag", [f"v1{chr(code)}x" for code in (0x2028, 0x200F, 0xE0041)])
def test_state_suggests_a_brief_that_names_the_tag(tmp_path: Path, tag: str) -> None:
    for args in (
        ["init", "-q", "-b", "main"],
        [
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
        ["update-ref", f"refs/tags/{tag}", "HEAD"],
    ):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    shown = CliRunner().invoke(app, ["state", "--repo", str(tmp_path)])
    assert shown.exit_code == ExitCode.SUCCESS, shown.stderr
    [command] = re.findall(r"Next: (reveille brief --from .+)$", shown.stdout, re.MULTILINE)

    words = _words(command.removeprefix("reveille "))

    assert words == ["brief", "--from", tag], (command, words)
