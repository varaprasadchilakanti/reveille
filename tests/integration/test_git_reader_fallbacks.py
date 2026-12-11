# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""What the reader does when Git is older or fails, which Git 2.55 here never does."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from git.exc import GitCommandError
from typer.testing import CliRunner

from reveille.adapters import git_reader
from reveille.adapters.git_reader import GitReader
from reveille.cli import ExitCode, app
from reveille.exceptions import RepositoryError

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "a.txt").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "a"],
        cwd=path,
        check=True,
    )
    return path


class _Runner:
    """Stands in for `GitReader._git()`; `fail` names commands that raise.

    `when`, if given, narrows the failure to the calls whose arguments it accepts.
    """

    def __init__(
        self,
        real: Any,
        fail: dict[str, int],
        worktrees: str = "",
        when: Callable[[tuple[str, ...], dict[str, Any]], bool] | None = None,
    ) -> None:
        self._real, self._fail, self._worktrees, self._when = real, fail, worktrees, when

    def __getattr__(self, command: str) -> Any:
        def call(*args: str, **options: Any) -> Any:
            key = command if command != "worktree" else f"worktree{'-z' if '-z' in args else ''}"
            if key in self._fail and (self._when is None or self._when(args, options)):
                raise GitCommandError(command, self._fail[key])
            if command == "worktree":
                return self._worktrees
            return getattr(self._real, command)(*args, **options)

        return call


def test_old_git_lists_worktrees_without_z(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reader = GitReader(repo)
    real = reader._git()
    records = "worktree /r\nHEAD 1\nbranch refs/heads/main\n\nworktree /w\ndetached\n"
    monkeypatch.setattr(
        reader, "_git", lambda extra=(): _Runner(real, {"worktree-z": 129}, records)
    )

    assert [w.path for w in reader._worktrees()] == ["/r", "/w"]


def test_worktrees_that_cannot_be_listed_cannot_run(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not "no other worktrees": that is an answer, and Git did not give it."""
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(
        reader, "_git", lambda extra=(): _Runner(real, {"worktree-z": 129, "worktree": 128})
    )

    with pytest.raises(RepositoryError, match="Git could not list the worktrees: exit 128"):
        reader.read_state()


def _tag(repo: Path, name: str) -> None:
    subprocess.run(["git", "update-ref", f"refs/tags/{name}", "HEAD"], cwd=repo, check=True)


@pytest.mark.parametrize("failing", ["describe", "rev_list"])
def test_a_tag_that_cannot_be_read_cannot_run(
    repo: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    """Not "no tag": state would say so, and brief would refuse for the wrong reason."""
    _tag(repo, "v1")
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _Runner(real, {failing: 128}))

    with pytest.raises(RepositoryError, match=r"Git could not .* exit 128"):
        reader.read_state()


def test_a_tag_lookup_that_cannot_run_is_not_no_tag(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tag(repo, "v1")
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _Runner(real, {"describe": 128}))

    with pytest.raises(RepositoryError, match="Git could not find the latest tag"):
        reader.latest_tag("HEAD")


def test_no_tag_is_none_when_git_finds_none(repo: Path) -> None:
    assert GitReader(repo).latest_tag("HEAD") is None


def test_a_tag_on_another_history_is_none(repo: Path) -> None:
    """Git's message differs from "no names found", and is translated: neither is read."""
    _tag(repo, "elsewhere")
    subprocess.run(["git", "checkout", "-q", "--orphan", "other"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "b"],
        cwd=repo,
        check=True,
    )

    assert GitReader(repo).latest_tag("HEAD") is None


def test_an_unreadable_git_version_is_none(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reader = GitReader(repo)

    class _NoVersion:
        def version(self) -> str:
            raise GitCommandError("version", 1)

    monkeypatch.setattr(git_reader, "_TimedGit", _NoVersion)
    git_reader._read_git_version.cache_clear()
    try:
        assert reader._git_version() is None
        assert reader._supports_since_as_filter() is False
    finally:
        monkeypatch.undo()
        git_reader._read_git_version.cache_clear()


def test_the_version_is_asked_once_per_process(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git_reader._read_git_version.cache_clear()
    asked: list[str] = []
    real = git_reader._TimedGit

    class _Counting(real):  # type: ignore[misc, valid-type]
        def version(self) -> str:
            asked.append("version")
            return str(super().version())

    monkeypatch.setattr(git_reader, "_TimedGit", _Counting)
    try:
        for _ in range(3):
            reader = GitReader(repo)
            reader.read_commits(None, None, None, [])
        assert asked == ["version"]
    finally:
        monkeypatch.undo()
        git_reader._read_git_version.cache_clear()


def test_a_rev_parse_failure_other_than_ownership_cannot_run(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_git(self: GitReader, extra: Any = ()) -> Any:
        return _Runner(self._repo.git, {"rev_parse": 128})

    monkeypatch.setattr(GitReader, "_git", failing_git)

    with pytest.raises(RepositoryError, match="Git cannot read"):
        GitReader(repo)


@pytest.mark.parametrize("failing", ["status", "for_each_ref"])
def test_a_git_failure_in_state_is_reported_as_git_s(
    repo: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    """Not as "a defect in Reveille": a corrupt index or a lock is the repository's."""
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _Runner(real, {failing: 128}))

    with pytest.raises(RepositoryError, match="Git could not read"):
        reader.read_state()


def test_a_tag_listing_failure_is_reported_as_git_s(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _Runner(real, {"rev_list": 128}))

    with pytest.raises(RepositoryError, match="Git could not list the tags"):
        reader.tags_in_range(None, None, None, None)


class _LogFails:
    """Stands in for `GitReader._git()`; a `git log` whose format matches raises.

    Only a call that waits for Git: a started process fails when it is read.
    """

    def __init__(self, real: Any, marker: str) -> None:
        self._real, self._marker = real, marker

    def __getattr__(self, command: str) -> Any:
        def call(*args: str, **kwargs: Any) -> Any:
            if (
                command == "log"
                and not kwargs.get("as_process")
                and any(self._marker in arg for arg in args)
            ):
                raise GitCommandError(command, 128)
            return getattr(self._real, command)(*args, **kwargs)

        return call


@pytest.mark.parametrize("marker", ["%an%x1f%ae", "trailers:key=Co-authored-by"])
def test_an_exclusion_whose_history_cannot_be_read_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch, marker: str
) -> None:
    """Either query failing would apply the exclusion to part of the history."""
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _LogFails(real, marker))

    with pytest.raises(RepositoryError, match="cannot be applied in full"):
        reader.read_commits(None, None, None, ["a@e.test"])


def test_without_an_exclusion_the_history_is_not_read_for_one(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _LogFails(real, "%an%x1f%ae"))

    assert len(reader.read_commits(None, None, None, [])) == 1


def test_unreadable_noreply_addresses_are_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without them an account splits in two and a noreply exclusion misses one half."""
    reader = GitReader(repo)
    real = reader._git()
    monkeypatch.setattr(reader, "_git", lambda extra=(): _LogFails(real, "--format=%ae"))

    with pytest.raises(RepositoryError, match="author addresses"):
        reader.read_commits(None, None, None, [])


def test_the_version_is_asked_once_when_readers_open_together(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`repos` opens readers on four threads at once."""
    git_reader._read_git_version.cache_clear()
    asked: list[str] = []
    real = git_reader._TimedGit

    class _Slow(real):  # type: ignore[misc, valid-type]
        def version(self) -> str:
            asked.append("version")
            time.sleep(0.2)  # long enough for every thread to ask before the answer
            return str(super().version())

    monkeypatch.setattr(git_reader, "_TimedGit", _Slow)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: GitReader(repo), range(4)))
        assert asked == ["version"]
    finally:
        monkeypatch.undo()
        git_reader._read_git_version.cache_clear()


def test_a_git_error_is_its_message_not_a_hint_before_it() -> None:
    """Reveille's own GIT_GRAFT_FILE makes Git print a deprecation hint first."""
    from git.exc import GitCommandError

    from reveille.adapters.git_reader import _git_error

    exc = GitCommandError(
        ["git", "status"],
        128,
        "hint: Support for <GIT_DIR>/info/grafts is deprecated\n"
        "hint: and will be removed\nfatal: bad object HEAD",
    )

    assert _git_error(exc) == "fatal: bad object HEAD"


@pytest.mark.parametrize(
    ("format_", "said"),
    [
        ("--format=%an%x1f%ae", "that --exclude-author is checked against"),
        (
            "%(trailers:key=Co-authored-by,valueonly,unfold,separator=%x1f)",
            "that --exclude-author is checked against",
        ),
        ("--format=%ae", "Failed to read the author addresses"),
    ],
    ids=["authors", "co-authors", "addresses"],
)
def test_a_failed_read_of_the_authors_exits_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch, format_: str, said: str
) -> None:
    """Exit 1 would say no commit matched; Git gave no answer, so it is exit 2.

    The first two reads serve `--exclude-author`; the addresses are read on every run.
    """
    real_git = GitReader._git

    def waits_for(args: tuple[str, ...], options: dict[str, Any]) -> bool:
        # Only a read that waits for Git; a streamed read fails through its records.
        return any(format_ in str(arg) for arg in args) and not options.get("as_process")

    def failing_git(self: GitReader, extra: Any = ()) -> Any:
        return _Runner(real_git(self, extra), {"log": 128}, when=waits_for)

    monkeypatch.setattr(GitReader, "_git", failing_git)

    result = CliRunner().invoke(
        app, ["summary", "--repo", str(repo), "--exclude-author", "nobody@e.test"]
    )

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert said in " ".join(result.stderr.split())


def test_a_failed_re_read_of_a_rename_exits_2(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A commit whose file list holds `=>` is read again with `-z`; if that fails, so does the read."""
    subprocess.run(["git", "mv", "a.txt", "b.txt"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "b"],
        cwd=repo,
        check=True,
    )
    real_git = GitReader._git

    def failing_git(self: GitReader, extra: Any = ()) -> Any:
        return _Runner(
            real_git(self, extra),
            {"log": 128},
            when=lambda args, _: "--numstat" in args and "-z" in args,
        )

    monkeypatch.setattr(GitReader, "_git", failing_git)

    result = CliRunner().invoke(
        app, ["generate", "--repo", str(repo), "--format", "json", "-o", "-"]
    )

    assert result.exit_code == ExitCode.CANNOT_RUN, result.stderr
    assert "could not read the files of 1 commit(s)" in " ".join(result.stderr.split())


def test_only_a_well_formed_record_s_hash_is_read_again(repo: Path) -> None:
    """A record the hash check did not trust is never handed to Git."""
    forged = b"not-a-hash\x1fA\x1fa@e.test\x1f0\x1fnot-a-hash\n1\t0\tx => y"

    assert GitReader(repo)._files_read_whole([forged], {}, ["--numstat", "--"]) == {}
