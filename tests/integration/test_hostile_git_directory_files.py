# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Files in a copied Git directory that Git would wait on, or that loop.

A named pipe where Git keeps `commondir` made several commands wait for a writer
that never came, past every deadline. A `.git` link to itself stopped `repos`
for every repository with a defect message. Each test runs the installed command
with a timeout, so a wait fails the test instead of the run.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.installed import installed_command

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="named pipes and links as on POSIX"),
]


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "a.py").write_text("1", encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "c"],
        cwd=path,
        check=True,
    )
    return path


def _run(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    command = installed_command()
    assert command is not None, "the console script is installed"
    return subprocess.run(
        [str(command), *args], cwd=cwd, capture_output=True, text=True, timeout=60
    )


@pytest.fixture
def piped(tmp_path: Path) -> Path:
    """A directory holding a good repository and one whose `commondir` is a named pipe."""
    _repo(tmp_path / "d" / "good")
    os.mkfifo(_repo(tmp_path / "d" / "bad") / ".git" / "commondir")
    return tmp_path / "d"


def test_generate_refuses_a_piped_commondir_without_waiting(piped: Path, tmp_path: Path) -> None:
    result = _run(
        "generate", "--repo", str(piped / "bad"), "-o", str(tmp_path / "r.html"), cwd=tmp_path
    )

    assert result.returncode == 2, result.stderr
    assert "not a regular file" in result.stderr


def test_repos_reports_a_piped_commondir_as_a_row(piped: Path) -> None:
    result = _run("repos", str(piped), cwd=piped)

    assert result.returncode == 0, result.stderr
    assert "- bad: not read" in result.stdout
    assert "- good: active" in result.stdout


def test_a_git_link_to_itself_is_one_row_not_read(tmp_path: Path) -> None:
    _repo(tmp_path / "d" / "good")
    (tmp_path / "d" / "loop").mkdir()
    (tmp_path / "d" / "loop" / ".git").symlink_to(".git")

    result = _run("repos", str(tmp_path / "d"), cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert "- good: active" in result.stdout
    assert "- loop: not read" in result.stdout
    assert "defect" not in result.stderr


@pytest.mark.parametrize(
    "name",
    [
        "info/sparse-checkout",
        "info/exclude",
        "info/attributes",
        "BISECT_START",
        "BISECT_LOG",
        "CHERRY_PICK_HEAD",
        "rebase-merge/head-name",
    ],
)
@pytest.mark.parametrize("command", ["summary", "state"])
def test_a_pipe_git_would_read_is_refused_at_once(tmp_path: Path, name: str, command: str) -> None:
    """Git itself waits on these; plain `git status` or `git log` hangs on one."""
    git_dir = _repo(tmp_path / "r") / ".git"
    (git_dir / name).parent.mkdir(parents=True, exist_ok=True)
    (git_dir / name).unlink(missing_ok=True)  # `git init` writes info/exclude
    os.mkfifo(git_dir / name)

    result = _run(command, "--repo", str(tmp_path / "r"), cwd=tmp_path)

    assert result.returncode == 2, result.stderr
    assert "not a regular file" in result.stderr
