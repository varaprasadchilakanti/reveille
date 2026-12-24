# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`repos` says why a repository that has commits counted none of them.

Its HEAD names a branch with no commits, or every commit is dated after a window
ending today: the row is `empty`, as `summary` there is a negative answer, with
the reason. No commit could be read: the row is `not_read`, as `summary` there
cannot run.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration

_ID = ["-c", "user.name=A", "-c", "user.email=a@e.test"]


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", *_ID, *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        env=None if env is None else {**os.environ, **env},
    ).stdout.strip()


def _git_stdin(cwd: Path, data: str, *args: str) -> str:
    """Pass `data` as bytes: text mode on Windows turns each LF into CRLF."""
    return (
        subprocess.run(
            ["git", *args], cwd=cwd, input=data.encode(), capture_output=True, check=True
        )
        .stdout.decode()
        .strip()
    )


def _with_a_commit(path: Path, date: str | None = None) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    (path / "f").write_text("f\n", encoding="utf-8")
    _git(path, "add", "f")
    env = None if date is None else {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    _git(path, "commit", "-qm", "c", env=env)
    return path


def _with_an_undatable_commit(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    blob = _git_stdin(path, "f\n", "hash-object", "-w", "--stdin")
    tree = _git_stdin(path, f"100644 blob {blob}\tf\n", "mktree")
    stamp = "99999999999999 +0000"
    commit = _git_stdin(
        path,
        f"tree {tree}\nauthor A <a@e.test> {stamp}\ncommitter A <a@e.test> {stamp}\n\nc\n",
        "hash-object",
        "-t",
        "commit",
        "-w",
        "--stdin",
    )
    _git(path, "update-ref", "refs/heads/main", commit)
    return path


def _repos(directory: Path, *options: str) -> tuple[int, dict[str, dict[str, object]]]:
    result = CliRunner().invoke(app, ["repos", str(directory), "--format", "json", *options])
    rows = {row["path"]: row for row in json.loads(result.stdout)["repositories"]}
    return result.exit_code, rows


def _mirror_on_a_missing_branch(tmp_path: Path, root: Path) -> None:
    source = _with_a_commit(tmp_path / "source")
    root.mkdir(parents=True, exist_ok=True)
    _git(tmp_path, "clone", "-q", "--mirror", str(source), str(root / "mirror.git"))
    _git(root / "mirror.git", "symbolic-ref", "HEAD", "refs/heads/master")


def test_a_mirror_whose_head_names_a_missing_branch_says_which_branch_has_commits(
    tmp_path: Path,
) -> None:
    root = tmp_path / "ws"
    _mirror_on_a_missing_branch(tmp_path, root)

    code, rows = _repos(root)

    assert code == ExitCode.SUCCESS
    assert rows["mirror.git"]["status"] == "empty"
    assert rows["mirror.git"]["branch"] == "master"
    assert rows["mirror.git"]["reason"] == (
        "HEAD names 'master', which has no commits; branch 'main' has some"
    )


def test_commits_all_dated_after_today_are_named_with_the_way_to_count_them(
    tmp_path: Path,
) -> None:
    _with_a_commit(tmp_path / "ws" / "future", "2099-01-01T00:00:00+00:00")

    code, rows = _repos(tmp_path / "ws")

    assert code == ExitCode.SUCCESS
    assert rows["future"]["status"] == "empty"
    reason = str(rows["future"]["reason"])
    assert reason.startswith("1 commit is dated after "), reason
    assert reason.endswith("; pass --until with a later date to count it"), reason


def test_commits_dated_after_an_until_given_are_named_with_the_way_to_count_them(
    tmp_path: Path,
) -> None:
    """`--until` is taken as asked, and the row says the commits are later."""
    _with_a_commit(tmp_path / "ws" / "future", "2099-01-01T00:00:00+00:00")

    _, rows = _repos(tmp_path / "ws", "--until", "2020-01-01")

    assert rows["future"]["status"] == "empty"
    assert rows["future"]["reason"] == (
        "1 commit is dated after 2020-01-01; pass --until with a later date to count it"
    )


def test_a_later_commit_git_cannot_read_loses_the_reason_not_the_row(tmp_path: Path) -> None:
    """Without `--until` the same repository is `not_read` (the test below)."""
    _with_an_undatable_commit(tmp_path / "ws" / "undatable")

    code, rows = _repos(tmp_path / "ws", "--until", "2020-01-01")

    assert code == ExitCode.SUCCESS
    assert rows["undatable"]["status"] == "empty"
    assert rows["undatable"]["reason"] is None


def test_an_until_after_the_commits_counts_them(tmp_path: Path) -> None:
    _with_a_commit(tmp_path / "ws" / "future", "2099-01-01T00:00:00+00:00")

    _, rows = _repos(tmp_path / "ws", "--until", "2099-12-31", "--days", "3650")

    assert rows["future"]["status"] == "active"


def test_a_repository_whose_commits_cannot_be_read_is_not_read(tmp_path: Path) -> None:
    """Alone in the directory, nothing was read, so the exit is 2 (ADR 0028)."""
    _with_an_undatable_commit(tmp_path / "ws" / "undatable")

    code, rows = _repos(tmp_path / "ws")

    assert code == ExitCode.CANNOT_RUN
    assert rows["undatable"]["status"] == "not_read"
    assert "could not be read" in str(rows["undatable"]["reason"])


def test_a_repository_with_no_commit_is_empty_without_a_reason(tmp_path: Path) -> None:
    """Control: a repository with nothing to count, and one dated today."""
    (tmp_path / "ws" / "none").mkdir(parents=True)
    _git(tmp_path / "ws" / "none", "init", "-q", "-b", "main")
    _with_a_commit(tmp_path / "ws" / "dated")

    code, rows = _repos(tmp_path / "ws")

    assert code == ExitCode.SUCCESS
    assert rows["none"]["status"] == "empty"
    assert rows["none"]["reason"] is None
    assert rows["dated"]["status"] == "active"


@pytest.mark.parametrize(
    ("output_format", "shown"),
    [
        ("text", "- mirror.git: empty (HEAD names 'master', which has no commits;"),
        ("markdown", "| empty: `HEAD names 'master', which has no commits;"),
        ("csv", "HEAD names 'master', which has no commits; branch 'main' has some"),
    ],
)
def test_every_format_gives_the_reason(tmp_path: Path, output_format: str, shown: str) -> None:
    root = tmp_path / "ws"
    _mirror_on_a_missing_branch(tmp_path, root)

    result = CliRunner().invoke(app, ["repos", str(root), "--format", output_format])

    assert shown in result.stdout, result.stdout


def test_an_undatable_commit_beside_an_older_one_leaves_the_row_dormant(tmp_path: Path) -> None:
    """The window is read as before; only a row with nothing counted is looked at again."""
    path = _with_a_commit(tmp_path / "ws" / "old", "2020-01-01T00:00:00+00:00")
    blob = _git(path, "rev-parse", "HEAD^{tree}")
    stamp = "99999999999999 +0000"
    commit = _git_stdin(
        path,
        (
            f"tree {blob}\nparent {_git(path, 'rev-parse', 'HEAD')}\n"
            f"author A <a@e.test> {stamp}\ncommitter A <a@e.test> {stamp}\n\nc\n"
        ),
        "hash-object",
        "-t",
        "commit",
        "-w",
        "--stdin",
    )
    _git(path, "update-ref", "refs/heads/main", commit)

    code, rows = _repos(tmp_path / "ws")

    assert code == ExitCode.SUCCESS
    assert rows["old"]["status"] == "dormant"
    assert rows["old"]["last_commit"] == "2020-01-01"


def test_a_mirror_with_tags_and_no_branch_names_a_tag(tmp_path: Path) -> None:
    source = _with_a_commit(tmp_path / "source")
    _git(source, "-c", "tag.gpgSign=false", "tag", "v1")
    root = tmp_path / "ws"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(root / "tags.git"))
    _git(source, "push", "-q", str(root / "tags.git"), "refs/tags/v1")

    _, rows = _repos(root)

    assert rows["tags.git"]["status"] == "empty"
    assert (
        rows["tags.git"]["reason"] == "HEAD names 'main', which has no commits; tag 'v1' has some"
    )


def test_the_rules_line_names_the_two_reasons_an_empty_row_gives(tmp_path: Path) -> None:
    _with_a_commit(tmp_path / "ws" / "dated")

    result = CliRunner().invoke(app, ["repos", str(tmp_path / "ws")])

    assert (
        "empty has no commit counted, and says why when HEAD names a branch with no commits "
        "or every commit is dated after today." in result.stdout
    ), result.stdout
