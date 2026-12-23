# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A file renamed in the window says where its earlier commits are.

Git reads a path's history without following renames, so `who-changed` and
`changed-with` count only the commits since the rename. They still do; a
notice names the old path and the commit that renamed it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _commit(repo: Path, message: str, day: str) -> None:
    when = {"GIT_AUTHOR_DATE": f"{day}T12:00:00Z", "GIT_COMMITTER_DATE": f"{day}T12:00:00Z"}
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", message],
        cwd=repo,
        check=True,
        env={**os.environ, **when},
    )


def _sha(repo: Path, rev: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", rev], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """old.py, three commits; renamed to new.py; one more, which also renames b.py."""
    path = tmp_path_factory.mktemp("rename") / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    for day in ("2025-01-01", "2025-01-02", "2025-01-03"):
        with (path / "old.py").open("a", encoding="utf-8") as file:
            file.write(f"line {day}\n")
        (path / "b.py").write_text(day, encoding="utf-8")
        _commit(path, day, day)
    subprocess.run(["git", "mv", "old.py", "new.py"], cwd=path, check=True)
    _commit(path, "rename", "2025-01-04")
    with (path / "new.py").open("a", encoding="utf-8") as file:
        file.write("after\n")
    (path / "kept.py").write_text("k", encoding="utf-8")
    # The commit that adds kept.py renames another file: kept.py was not renamed.
    subprocess.run(["git", "mv", "b.py", "c.py"], cwd=path, check=True)
    _commit(path, "after", "2025-01-05")
    return path


def _run(repo: Path, *args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, [*args, "--repo", str(repo), "--since", "2000-01-01"])
    return result.exit_code, result.stdout, " ".join(result.stderr.split())


@pytest.mark.parametrize("command", ["who-changed", "changed-with"])
def test_a_renamed_file_names_its_old_path(repo: Path, command: str) -> None:
    code, out, err = _run(repo, command, "new.py")

    assert code == ExitCode.SUCCESS, err
    renamed = _sha(repo, "HEAD~1")[:12]
    assert f"'new.py' was renamed from 'old.py' in {renamed}" in err
    assert f"reveille {command} old.py" in err
    assert "2 commits" in out, "the counts are Git's, not followed across the rename"


@pytest.mark.parametrize("command", ["who-changed", "changed-with"])
@pytest.mark.parametrize("path", ["b.py", "kept.py", "old.py"])
def test_a_file_never_renamed_into_has_no_notice(repo: Path, command: str, path: str) -> None:
    """Positive control: added, edited, or the old name itself."""
    code, _out, err = _run(repo, command, path)

    assert code == ExitCode.SUCCESS, err
    assert "renamed from" not in err


def test_the_notice_is_a_json_line_under_json(repo: Path) -> None:
    code, out, err = _run(repo, "who-changed", "new.py", "--format", "json")

    assert code == ExitCode.SUCCESS, err
    assert "renamed from" in err
    assert "renamed" not in out
