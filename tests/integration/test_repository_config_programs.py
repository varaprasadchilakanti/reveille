"""A program a repository's own configuration names is not run by any read.

`log.showSignature=true` in `.git/config` makes every `git log` verify
signatures by running `gpg.program`, which that same file can name. A
repository handed over as a directory carries its `.git/config`. Every read
pins the setting off, so the program never runs.
"""

from __future__ import annotations

import stat
import subprocess
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from reveille.cli import ExitCode, app


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    return (
        subprocess.run(
            ["git", "-c", "user.name=Ana", "-c", "user.email=ana@e.test", *args],
            cwd=repo,
            check=True,
            input=None
            if stdin is None
            else stdin.encode(),  # bytes: text mode writes CRLF on Windows
            capture_output=True,
        )
        .stdout.decode()
        .strip()
    )


@pytest.fixture()
def hostile(tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose head commit carries a signature header, and whose
    configuration asks every log to verify it with a marker-writing script."""
    repo = tmp_path / "repo"
    repo.mkdir()
    marker = tmp_path / "ran"
    program = tmp_path / "fake-gpg"
    program.write_text(f"#!/bin/sh\ntouch '{marker.as_posix()}'\nexit 1\n", encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IEXEC)

    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "c")
    tree, parent = _git(repo, "write-tree"), _git(repo, "rev-parse", "HEAD")
    signed = (
        f"tree {tree}\nparent {parent}\n"
        "author Ana <ana@e.test> 1700000000 +0000\n"
        "committer Ana <ana@e.test> 1700000000 +0000\n"
        "gpgsig -----BEGIN PGP SIGNATURE-----\n \n -----END PGP SIGNATURE-----\n\nsigned\n"
    )
    sha = _git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=signed)
    _git(repo, "update-ref", "refs/heads/main", sha)
    _git(repo, "config", "log.showSignature", "true")
    _git(repo, "config", "gpg.program", program.as_posix())

    # Guard the guard: plain Git does run it.
    subprocess.run(["git", "log", "-1"], cwd=repo, capture_output=True, check=False)
    assert marker.exists(), "the fixture does not make git log run the program"
    marker.unlink()
    return repo, marker


_EXCLUDING = ["--exclude-author", "nobody@e.test"]
_COMMANDS = {
    "generate": ["generate", "-o", "-", *_EXCLUDING],
    "summary": ["summary", *_EXCLUDING],
    # The head commit changed no file: with a path excluded it is read by hash.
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


@pytest.mark.integration
@pytest.mark.parametrize("command", _COMMANDS.values(), ids=_COMMANDS.keys())
def test_no_read_runs_the_signature_program(hostile: tuple[Path, Path], command: list[str]) -> None:
    repo, marker = hostile
    result = CliRunner().invoke(app, [*command, "--repo", str(repo)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert not marker.exists(), "a program named in the repository's .git/config ran"


@pytest.mark.integration
def test_repos_runs_no_signature_program(hostile: tuple[Path, Path]) -> None:
    repo, marker = hostile
    result = CliRunner().invoke(app, ["repos", str(repo.parent)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert not marker.exists(), "a program named in the repository's .git/config ran"
