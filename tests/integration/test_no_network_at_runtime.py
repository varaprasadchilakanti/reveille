# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0
"""No command opens a network connection from Python, and Git's children do not fetch.

Python's sockets are refused outright. For Git's children, the case checked is the one a local
repository can cause: a partial clone fetching a missing object from its promisor remote. That
remote is a listener on 127.0.0.1; plain Git connects to it, and Reveille's Git runner does not.
Git's other transports are reached only by commands Reveille does not run (fetch, push, clone).
"""

from __future__ import annotations

import os
import socket
import stat
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
import typer
from git.exc import GitCommandError
from typer.testing import CliRunner

from reveille.adapters.git_reader import _NO_TRANSPORT, _TimedGit
from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


class NetworkCallError(AssertionError):
    """Raised by every refused socket call."""


_ATTEMPTS: list[str] = []


def _refuse(*_args: object, **_kwargs: object) -> None:
    _ATTEMPTS.append("socket")
    raise NetworkCallError("a network call was attempted")


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    _ATTEMPTS.clear()
    for name in ("connect", "connect_ex", "send", "sendall", "sendto"):
        monkeypatch.setattr(socket.socket, name, _refuse)
    for name in ("create_connection", "getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, name, _refuse)


# One more copy of the helper the TODO in tests/conftest.py would share.
def _git(repo: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "A",
        "GIT_AUTHOR_EMAIL": "a@e.test",
        "GIT_COMMITTER_NAME": "A",
        "GIT_COMMITTER_EMAIL": "a@e.test",
    }
    subprocess.run(["git", *args], cwd=repo, check=True, env=env, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    (path / "src").mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    for n in range(3):
        (path / "src" / "a.py").write_text(f"{n}\n", encoding="utf-8")
        _git(path, "add", "-A")
        _git(path, "commit", "-qm", f"c{n}")
        if n == 0:
            _git(path, "tag", "v1")
    return path


def test_the_refusal_fires(no_network: None) -> None:
    with pytest.raises(NetworkCallError):
        socket.create_connection(("127.0.0.1", 9))


_EVERY_COMMAND = [
    ["generate", "-o", "{out}/report.html"],
    ["generate", "--format", "json", "-o", "{out}/report.json"],
    ["generate", "--format", "csv", "-o", "{out}/report.csv"],
    ["summary", "--format", "json"],
    ["state", "--format", "json"],
    ["brief", "--format", "json"],
    ["who-changed", "src", "--format", "json"],
    ["changed-with", "src/a.py", "--format", "json"],
    ["repos", "{parent}", "--format", "json"],
    ["validate"],
    ["init", "-o", "{out}/reveille.toml"],
    ["capabilities", "--format", "json"],
    ["skill"],
    ["help"],
]


def _registered() -> set[str]:
    return set(typer.main.get_command(app).commands)


def test_every_registered_command_is_run_without_the_network() -> None:
    """A new command fails here until it is added to the list below."""
    assert {argv[0] for argv in _EVERY_COMMAND} == _registered()


@pytest.mark.parametrize(
    "argv",
    _EVERY_COMMAND,
    ids=lambda argv: " ".join(argv[:3]),
)
def test_a_command_runs_without_the_network(
    argv: list[str], repo: Path, tmp_path: Path, no_network: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    out = tmp_path / "out"
    out.mkdir()
    args = [a.format(out=out, parent=repo.parent) for a in argv]

    result = CliRunner().invoke(app, args)

    assert not _ATTEMPTS, f"{' '.join(argv)} attempted a network call"
    assert result.exit_code == ExitCode.SUCCESS, f"{' '.join(argv)}: {result.output}"


class _Listener:
    """A TCP listener on 127.0.0.1 that counts the connections it accepts."""

    def __init__(self) -> None:
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(8)
        self.server.settimeout(0.05)
        self.port = self.server.getsockname()[1]
        self.connections = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _ = self.server.accept()
            except TimeoutError:
                continue
            self.connections += 1
            connection.close()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self.server.close()


@pytest.fixture
def listener() -> Iterator[_Listener]:
    running = _Listener()
    yield running
    running.close()


def _partial_clone_missing_a_blob(repo: Path, port: int) -> str:
    """Make `repo` a partial clone of a remote on `port`, with one blob not here; return it."""
    blob = subprocess.run(
        ["git", "rev-parse", "HEAD:src/a.py"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    loose = repo / ".git" / "objects" / blob[:2] / blob[2:]
    # Git writes objects read-only, and Windows does not remove a read-only file.
    loose.chmod(stat.S_IWRITE | stat.S_IREAD)
    loose.unlink()
    _git(repo, "config", "core.repositoryformatversion", "1")
    _git(repo, "config", "extensions.partialClone", "origin")
    _git(repo, "config", "remote.origin.promisor", "true")
    _git(repo, "config", "remote.origin.url", f"http://127.0.0.1:{port}/r.git")
    return blob


def _plain_git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    clean = {k: v for k, v in os.environ.items() if k not in _NO_TRANSPORT}
    subprocess.run(["git", *args], cwd=repo, env={**clean, **(env or {})}, capture_output=True)


def test_plain_git_fetches_a_missing_object_from_the_listener(
    repo: Path, listener: _Listener
) -> None:
    """The positive control: without the pins, this repository makes Git connect."""
    blob = _partial_clone_missing_a_blob(repo, listener.port)

    _plain_git(repo, "cat-file", "-p", blob)

    assert listener.connections > 0


@pytest.mark.parametrize("pin", sorted(_NO_TRANSPORT))
def test_each_pin_alone_stops_the_fetch(repo: Path, listener: _Listener, pin: str) -> None:
    blob = _partial_clone_missing_a_blob(repo, listener.port)

    _plain_git(repo, "cat-file", "-p", blob, env={pin: _NO_TRANSPORT[pin]})

    assert listener.connections == 0


def test_reveilles_git_runner_does_not_fetch_a_missing_object(
    repo: Path, listener: _Listener
) -> None:
    """Called past the partial-clone refusal, the runner's environment alone keeps Git local."""
    blob = _partial_clone_missing_a_blob(repo, listener.port)

    with pytest.raises(GitCommandError, match=blob[:7]):
        _TimedGit(str(repo)).cat_file("-p", blob)

    assert listener.connections == 0


# The commands that open no repository.
_OPENS_NO_REPOSITORY = {"init", "capabilities", "skill", "help"}
_READS_A_REPOSITORY = [
    ["generate", "--format", "json", "-o", "-"],
    ["summary", "--format", "json"],
    ["state", "--format", "json"],
    ["brief", "--format", "json"],
    ["who-changed", "src/a.py", "--format", "json"],
    ["changed-with", "src/a.py", "--format", "json"],
    ["repos", "{parent}", "--format", "json"],
    ["validate"],
]


def test_every_command_that_opens_a_repository_is_tried_on_a_partial_clone() -> None:
    """A new command fails here until it is added to one of the two lists."""
    assert {argv[0] for argv in _READS_A_REPOSITORY} == _registered() - _OPENS_NO_REPOSITORY


@pytest.mark.parametrize(
    "argv",
    _READS_A_REPOSITORY,
    ids=lambda argv: argv[0],
)
def test_every_command_refuses_a_partial_clone_and_connects_nowhere(
    argv: list[str], repo: Path, listener: _Listener, monkeypatch: pytest.MonkeyPatch
) -> None:
    _partial_clone_missing_a_blob(repo, listener.port)
    monkeypatch.chdir(repo)

    result = CliRunner().invoke(app, [a.format(parent=repo.parent) for a in argv])

    assert result.exit_code == ExitCode.CANNOT_RUN, result.output
    assert "partial clone" in " ".join(result.output.split())
    assert listener.connections == 0
