# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""With a path excluded, a commit that changed no file is still counted.

Git selects commits by the files they changed, so an exclusion pathspec alone
would leave out an empty commit, which changed no excluded path either.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import git
import pytest
from typer.testing import CliRunner

from reveille.adapters.git_reader import GitReader
from reveille.cli import ExitCode, app
from reveille.exceptions import RepositoryError

pytestmark = pytest.mark.integration


def _commit(repo: Path, who: str, *args: str) -> None:
    subprocess.run(
        ["git", "-c", f"user.name={who}", "-c", f"user.email={who}@e.test", "commit", "-q", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.mark.parametrize(
    ("excluded", "commits", "authors"), [([], 3, 2), (["a"], 2, 2), (["zz"], 3, 2)]
)
def test_an_empty_commit_is_counted_whatever_path_is_excluded(
    tmp_path: Path, excluded: list[str], commits: int, authors: int
) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    for name in ("a", "b"):
        (tmp_path / name).write_text(name, encoding="utf-8")
        subprocess.run(["git", "add", name], cwd=tmp_path, check=True)
        _commit(tmp_path, "A", "-m", name)
    _commit(tmp_path, "B", "--allow-empty", "-m", "empty")
    options = [arg for path in excluded for arg in ("--exclude-path", path)]

    result = CliRunner().invoke(
        app, ["summary", "--repo", str(tmp_path), *options, "--format", "json"]
    )

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    totals = json.loads(result.stdout)["totals"]
    assert (totals["commits"], totals["authors"]) == (commits, authors)
    assert ("matched no file" in result.stderr) == (excluded == ["zz"]), result.stderr


def _repo_with_an_empty_commit(repo: Path, message: str = "empty") -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "a").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "a"], cwd=repo, check=True)
    _commit(repo, "A", "-m", "a")
    _commit(repo, "B", "--allow-empty", "-m", message)


def _summary(repo: Path, *args: str) -> dict[str, int]:
    result = CliRunner().invoke(app, ["summary", "--repo", str(repo), *args, "--format", "json"])
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    totals: dict[str, int] = json.loads(result.stdout)["totals"]
    return totals


def test_an_empty_commit_keeps_its_co_author(tmp_path: Path) -> None:
    _repo_with_an_empty_commit(tmp_path, "empty\n\nCo-authored-by: Cy <cy@e.test>")
    output = tmp_path / "r.json"

    args = ["generate", "--repo", str(tmp_path), "--exclude-path", "zz", "--format", "json"]
    result = CliRunner().invoke(app, [*args, "-o", str(output)])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert [c["email"] for c in payload["co_authors_only"]] == ["cy@e.test"]
    assert "did not line up" not in result.stderr


def test_an_empty_commit_outside_the_window_is_not_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "a").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "a"], cwd=tmp_path, check=True)
    _commit(tmp_path, "A", "-m", "a")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2001-01-01T00:00:00Z")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2001-01-01T00:00:00Z")
    _commit(tmp_path, "B", "--allow-empty", "-m", "old")

    totals = _summary(tmp_path, "--exclude-path", "zz", "--since", "2010-01-01")

    assert (totals["commits"], totals["authors"]) == (1, 1)


def test_a_forged_record_cannot_make_an_excluded_commit_count(tmp_path: Path) -> None:
    """A name holding a whole record for a commit that changed only an excluded path."""
    _repo_with_an_empty_commit(tmp_path)
    (tmp_path / "b").write_text("1", encoding="utf-8")
    subprocess.run(["git", "add", "b"], cwd=tmp_path, check=True)
    _commit(tmp_path, "C", "-m", "b only")
    victim = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=tmp_path, check=True, capture_output=True, text=True
    ).stdout.strip()
    (tmp_path / "b").write_text("2", encoding="utf-8")
    forged = f"Eve\x1e{victim}\x1fMal\x1fm@e.test\x1f1700000000\x1f{victim}\x1eX"
    _commit(tmp_path, forged, "-am", "b again")

    totals = _summary(tmp_path, "--exclude-path", "b")

    assert totals["commits"] == 2  # `a` and the empty commit


def test_a_read_of_one_path_adds_no_empty_commit(tmp_path: Path) -> None:
    """An empty commit did not change the path asked about, whatever is excluded."""
    _repo_with_an_empty_commit(tmp_path)

    commits = GitReader(tmp_path).read_commits(None, None, None, [], path="a", exclude_paths=["zz"])

    assert [c.author_name for c in commits] == ["A"]


def test_a_git_failure_finding_empty_commits_fails_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _repo_with_an_empty_commit(tmp_path)
    call = git.cmd.Git._call_process

    def failing(self: git.cmd.Git, method: str, *args: str, **kwargs: object) -> object:
        # The listing of commits that changed any path fails.
        if method == "rev_list" and ":(top)" in args:
            raise git.GitCommandError(["git", "rev-list"], 128, b"fatal: broken")
        return call(self, method, *args, **kwargs)

    monkeypatch.setattr(git.cmd.Git, "_call_process", failing)

    with pytest.raises(RepositoryError, match="could not list the commits"):
        GitReader(tmp_path).read_commits(None, None, None, [], exclude_paths=["zz"])


def test_a_change_a_merge_did_not_keep_is_not_taken_for_empty(tmp_path: Path) -> None:
    """History simplification would hide it from the listing of commits that changed a path."""
    _repo_with_an_empty_commit(tmp_path)
    git_ = ["git", "-c", "user.name=D", "-c", "user.email=D@e.test"]
    subprocess.run([*git_, "checkout", "-q", "-b", "side"], cwd=tmp_path, check=True)
    (tmp_path / "s").write_text("s", encoding="utf-8")
    subprocess.run(["git", "add", "s"], cwd=tmp_path, check=True)
    _commit(tmp_path, "D", "-m", "side")
    subprocess.run([*git_, "checkout", "-q", "main"], cwd=tmp_path, check=True)
    subprocess.run(
        [*git_, "merge", "-q", "-s", "ours", "--no-edit", "side"], cwd=tmp_path, check=True
    )

    assert _summary(tmp_path, "--exclude-path", "zz") == _summary(tmp_path)


def test_commits_of_one_time_keep_their_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The name shown is the latest commit's; a tie is broken in log order, as without
    the option, so the shown name does not change."""
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2020-01-01T00:00:00Z")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-01T00:00:00Z")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "a").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "a"], cwd=tmp_path, check=True)
    for name, args in (("Old", ["-m", "a"]), ("New", ["--allow-empty", "-m", "e"])):
        subprocess.run(
            [
                "git",
                "-c",
                f"user.name={name}",
                "-c",
                "user.email=one@e.test",
                "commit",
                "-q",
                *args,
            ],
            cwd=tmp_path,
            check=True,
        )

    def names(*args: str) -> list[str]:
        output = tmp_path / "r.json"
        result = CliRunner().invoke(
            app, ["generate", "--repo", str(tmp_path), "--format", "json", "-o", str(output), *args]
        )
        assert result.exit_code == ExitCode.SUCCESS, result.stderr
        return [c["name"] for c in json.loads(output.read_text(encoding="utf-8"))["contributors"]]

    assert names("--exclude-path", "zz") == names()
