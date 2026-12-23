# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`state` text and Markdown say a worktree is locked or prunable, as its JSON does."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(tmp_path: Path) -> Path:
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
    for name in ("gone", "kept", "plain"):
        subprocess.run(
            ["git", "worktree", "add", "-q", "-b", name, str(tmp_path / name)], cwd=path, check=True
        )
    subprocess.run(["git", "worktree", "lock", str(tmp_path / "kept")], cwd=path, check=True)
    shutil.rmtree(tmp_path / "gone")
    return path


def _state(repo: Path, output_format: str) -> str:
    result = CliRunner().invoke(app, ["state", "--repo", str(repo), "--format", output_format])
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    return result.stdout


@pytest.mark.parametrize("output_format", ["text", "markdown"])
def test_each_flag_is_shown(repo: Path, output_format: str) -> None:
    out = _state(repo, output_format)
    where = repo.parent

    assert f"{(where / 'gone').as_posix()} (gone) prunable" in out
    assert f"{(where / 'kept').as_posix()} (kept) locked" in out
    assert f"{(where / 'plain').as_posix()} (plain)" in out
    assert f"{(where / 'plain').as_posix()} (plain) " not in out


def test_the_flags_agree_with_json(repo: Path) -> None:
    flags = {
        Path(w["path"]).name: (w["locked"], w["prunable"])
        for w in json.loads(_state(repo, "json"))["worktrees"]
    }

    assert flags["gone"] == (False, True)
    assert flags["kept"] == (True, False)
    assert flags["plain"] == (False, False)
