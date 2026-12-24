# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0
"""More programs a repository's own configuration names, which no read runs.

`.git/config` can name a textconv driver, an external diff program, an SSH
signature program and a hooks directory. Plain Git runs each of them for an
ordinary read; Reveille's reads run none. Each program touches a marker; each
fixture is checked against plain Git first, so a test cannot pass because the
program was never reachable.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ana",
    "GIT_AUTHOR_EMAIL": "ana@e.test",
    "GIT_COMMITTER_NAME": "Ana",
    "GIT_COMMITTER_EMAIL": "ana@e.test",
}


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    return (
        subprocess.run(
            ["git", *args],
            cwd=repo,
            env=_ENV,
            check=True,
            input=(stdin or "").encode(),  # bytes: text mode writes CRLF on Windows
            capture_output=True,
            timeout=30,
        )
        .stdout.decode()
        .strip()
    )


def _program(path: Path, marker: Path) -> str:
    path.write_text(f"#!/bin/sh\ntouch '{marker.as_posix()}'\nexit 0\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path.as_posix()


def _textconv(repo: Path, program: str) -> list[str]:
    _git(repo, "config", "diff.x.textconv", program)
    return ["log", "-p", "-1", "HEAD"]


def _external(repo: Path, program: str) -> list[str]:
    _git(repo, "config", "diff.external", program)
    return ["diff", "HEAD~1", "HEAD"]


def _ssh_signature(repo: Path, program: str) -> list[str]:
    _git(repo, "config", "gpg.format", "ssh")
    _git(repo, "config", "gpg.ssh.program", program)
    _git(repo, "config", "gpg.ssh.allowedSignersFile", os.devnull)
    _git(repo, "config", "log.showSignature", "true")
    tree, parent = _git(repo, "write-tree"), _git(repo, "rev-parse", "HEAD")
    signed = (
        f"tree {tree}\nparent {parent}\n"
        "author Ana <ana@e.test> 1700000000 +0000\n"
        "committer Ana <ana@e.test> 1700000000 +0000\n"
        "gpgsig -----BEGIN SSH SIGNATURE-----\n U1NIU0lH\n -----END SSH SIGNATURE-----\n"
        "\nsigned\n"
    )
    sha = _git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=signed)
    _git(repo, "update-ref", "refs/heads/main", sha)
    return ["log", "-1"]


def _hooks(repo: Path, program: str) -> list[str]:
    hooks = repo.parent / "hooks"
    hooks.mkdir()
    for name in ("post-index-change", "reference-transaction", "post-checkout"):
        shutil.copy2(program, hooks / name)
    _git(repo, "config", "core.hooksPath", hooks.as_posix())
    return ["status"]


_PROGRAMS = {
    "textconv": _textconv,
    "diff.external": _external,
    "gpg.ssh.program": _ssh_signature,
    "core.hooksPath": _hooks,
}


@pytest.fixture(params=sorted(_PROGRAMS))
def hostile(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose config names one program, which plain Git is seen to run."""
    repo = tmp_path / "repo"
    repo.mkdir()
    marker = tmp_path / "ran"
    _git(repo, "init", "-q", "-b", "main")
    (repo / ".gitattributes").write_text("*.txt diff=x\n", encoding="utf-8")
    for n in range(2):
        (repo / "a.txt").write_text(f"{n}\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", f"c{n}")
    control = _PROGRAMS[request.param](repo, _program(tmp_path / "program", marker))
    # A newer time with the same content: a status that may write refreshes the index.
    os.utime(repo / "a.txt", (1_800_000_000, 1_800_000_000))

    subprocess.run(["git", *control], cwd=repo, env=_ENV, capture_output=True, timeout=30)
    assert marker.exists(), f"plain `git {' '.join(control)}` does not run the program"
    marker.unlink()
    os.utime(repo / "a.txt", (1_800_000_100, 1_800_000_100))
    return repo, marker


_EXCLUDING = ["--exclude-author", "nobody@e.test"]
_COMMANDS = {
    "generate": ["generate", "-o", "-", *_EXCLUDING],
    "summary": ["summary", *_EXCLUDING],
    "summary-excluding-a-path": ["summary", "--exclude-path", "zz"],
    "who-changed": ["who-changed", "a.txt", *_EXCLUDING],
    "changed-with": ["changed-with", "a.txt", *_EXCLUDING],
    "validate": ["validate"],
    "state": ["state"],
    "brief": ["brief", "--since", "2000-01-01", *_EXCLUDING],
}
# Opens no repository; `repos` takes a directory and has its own test below.
_NOT_HERE = {"init", "capabilities", "skill", "help", "repos"}


def test_every_command_that_reads_a_repository_is_listed() -> None:
    """A new command fails here until it is added to `_COMMANDS`."""
    listed = {argv[0] for argv in _COMMANDS.values()}
    assert listed == set(typer.main.get_command(app).commands) - _NOT_HERE


@pytest.mark.parametrize("command", _COMMANDS.values(), ids=_COMMANDS.keys())
def test_no_read_runs_a_program_the_repository_names(
    hostile: tuple[Path, Path], command: list[str]
) -> None:
    repo, marker = hostile
    result = CliRunner().invoke(app, [*command, "--repo", str(repo)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert not marker.exists(), "a program named in the repository's .git/config ran"


def test_repos_runs_no_program_the_repository_names(hostile: tuple[Path, Path]) -> None:
    repo, marker = hostile
    result = CliRunner().invoke(app, ["repos", str(repo.parent)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert not marker.exists(), "a program named in the repository's .git/config ran"
