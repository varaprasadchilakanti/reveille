# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`reveille changed-with`: the files that changed in the same commits as a path."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.adapters.git_reader import GitReader
from reveille.cli import ExitCode, app
from reveille.domain.cochange import LARGE_COMMIT_FILES
from reveille.exceptions import RepositoryError

pytestmark = pytest.mark.integration


def _commit(repo: Path, day: int, files: dict[str, str], email: str = "ana@e.test") -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    when = f"2026-01-{day:02d}T12:00:00+00:00"
    subprocess.run(
        ["git", "-c", "user.name=Ana Secret", "-c", f"user.email={email}", "commit", "-qm", "c"],
        cwd=repo,
        check=True,
        env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
    )
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """`a.py` changed three times: twice with `b.py`, once with `c.md`; `d.py` alone."""
    path = tmp_path / "r"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    _commit(path, 1, {"a.py": "1", "b.py": "1"})
    _commit(path, 2, {"a.py": "2", "c.md": "1"})
    _commit(path, 3, {"a.py": "3", "b.py": "2"})
    _commit(path, 4, {"d.py": "1"})
    return path


def _run(repo: Path, *args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, ["changed-with", "--repo", str(repo), *args])
    assert isinstance(result.exception, (SystemExit, type(None))), result.exception
    return result.exit_code, result.stdout, result.stderr


def _json(repo: Path, *args: str) -> dict:
    code, out, err = _run(repo, *args, "--format", "json")
    assert code == ExitCode.SUCCESS, err
    return json.loads(out)


def test_files_are_ranked_by_the_commits_they_shared(repo: Path) -> None:
    document = _json(repo, "a.py")

    assert document["document"] == "changed-with"
    assert document["commits"] == 3
    assert [(f["path"], f["commits"]) for f in document["files"]["list"]] == [
        ("b.py", 2),
        ("c.md", 1),
    ]


def test_text_names_each_file_with_its_count_and_latest_commit(repo: Path) -> None:
    code, out, _ = _run(repo, "a.py")

    assert code == ExitCode.SUCCESS
    latest = subprocess.run(
        ["git", "log", "-1", "--format=%H", "--", "b.py"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert f"- b.py: 2, last in {latest[:12]}" in out
    assert "not files that depend on each other" in out


def test_no_person_is_named_in_any_format(repo: Path) -> None:
    for args in ((), ("--format", "json")):
        code, out, err = _run(repo, "a.py", *args)
        assert code == ExitCode.SUCCESS, err
        assert "Ana" not in out + err
        assert "ana@e.test" not in out + err


def test_an_excluded_path_is_not_listed(repo: Path) -> None:
    document = _json(repo, "a.py", "--exclude-path", "c.md")

    assert [f["path"] for f in document["files"]["list"]] == ["b.py"]


def test_an_excluded_commit_is_not_counted(repo: Path) -> None:
    first = subprocess.run(
        ["git", "rev-list", "--max-parents=0", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    document = _json(repo, "a.py", "--exclude-commit", first)

    assert document["commits"] == 2
    assert [(f["path"], f["commits"]) for f in document["files"]["list"]] == [
        ("b.py", 1),
        ("c.md", 1),
    ]


def test_a_commit_changing_more_than_the_limit_is_left_out(repo: Path) -> None:
    sweep = {f"gen/f{i}.txt": "x" for i in range(LARGE_COMMIT_FILES)}
    _commit(repo, 5, {"a.py": "4", **sweep})

    document = _json(repo, "a.py")

    assert document["commits"] == 4
    assert document["large_commits_left_out"] == 1
    assert not any(f["path"].startswith("gen/") for f in document["files"]["list"])


def test_text_states_what_was_left_out_and_what_was_not_shown(repo: Path) -> None:
    sweep = {f"gen/f{i}.txt": "x" for i in range(LARGE_COMMIT_FILES)}
    _commit(repo, 5, {"a.py": "4", **sweep})

    code, out, _ = _run(repo, "a.py", "--limit", "1")

    assert code == ExitCode.SUCCESS
    assert f"Left out: 1 commit that changed more than {LARGE_COMMIT_FILES} files." in out
    assert "and 1 more file." in out


def test_a_directory_that_is_no_repository_cannot_run(tmp_path: Path) -> None:
    code, _, err = _run(tmp_path, "a.py")

    assert code == ExitCode.CANNOT_RUN
    assert err.startswith("Error: ")


def test_no_commit_lists_nothing_and_an_unknown_one_is_an_error(repo: Path) -> None:
    reader = GitReader(repo)

    assert reader.changed_files([]) == []
    with pytest.raises(RepositoryError, match="Git could not list the files"):
        reader.changed_files(["0" * 40])


@pytest.mark.skipif(os.name == "nt", reason="Windows forbids a line feed in a file name")
def test_a_name_that_begins_with_a_line_feed_is_its_own_file(repo: Path) -> None:
    _commit(repo, 5, {"a.py": "4", "\nlead": "1"})
    _commit(repo, 6, {"a.py": "5", "lead": "1"})

    listed = {f["path"]: f["commits"] for f in _json(repo, "a.py")["files"]["list"]}

    assert (listed["\nlead"], listed["lead"]) == (1, 1)


def test_a_large_commit_stays_out_when_an_exclusion_shrinks_it(repo: Path) -> None:
    sweep = {f"vendor/f{i}.txt": "x" for i in range(LARGE_COMMIT_FILES)}
    _commit(repo, 5, {"a.py": "4", "e.py": "1", **sweep})

    document = _json(repo, "a.py", "--exclude-path", "vendor")

    assert document["large_commits_left_out"] == 1
    assert "e.py" not in [f["path"] for f in document["files"]["list"]]


def test_a_shallow_clones_oldest_commit_is_left_out(repo: Path, tmp_path: Path) -> None:
    """Its parent is not in the clone, so Git lists every file in its tree as changed."""
    _commit(repo, 5, {"a.py": "4", "e.py": "1"})
    clone = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", repo.as_uri(), str(clone)], check=True)

    document = _json(clone, "a.py")

    assert document["commits"] == 1
    assert document["shallow_boundary_left_out"] == 1
    assert document["files"]["list"] == []
    assert "Left out: 1 commit at the shallow clone's edge" in _run(clone, "a.py")[1]


def test_when_every_commit_is_left_out_it_does_not_say_nothing_changed(
    repo: Path, tmp_path: Path
) -> None:
    clone = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", repo.as_uri(), str(clone)], check=True)

    code, out, _ = _run(clone, "d.py")

    assert code == ExitCode.SUCCESS
    assert "No other file changed" not in out
    assert "No commit was counted" in out
    assert "git fetch --unshallow" in out


def test_a_path_changed_only_in_large_commits_says_none_was_counted(repo: Path) -> None:
    sweep = {f"gen/f{i}.txt": "x" for i in range(LARGE_COMMIT_FILES)}
    _commit(repo, 5, {"x.py": "1", **sweep})

    code, out, _ = _run(repo, "x.py")

    assert code == ExitCode.SUCCESS
    assert "No commit was counted, so no other file is listed." in out
    assert "A wider window can hold smaller commits." in out
    assert "--unshallow" not in out


def test_the_list_is_bounded_and_says_so(repo: Path) -> None:
    document = _json(repo, "a.py", "--limit", "1")

    assert document["files"] == {
        "total": 2,
        "truncated": True,
        "list": [document["files"]["list"][0]],
    }


def test_a_directory_counts_only_files_outside_it(repo: Path) -> None:
    _commit(repo, 5, {"src/x.py": "1", "src/y.py": "1", "a.py": "5"})

    document = _json(repo, "src")

    assert [f["path"] for f in document["files"]["list"]] == ["a.py"]


def test_a_path_changed_alone_says_nothing_else_changed(repo: Path) -> None:
    code, out, _ = _run(repo, "d.py")

    assert code == ExitCode.SUCCESS
    assert "No other file changed in the same commits." in out


def test_a_path_no_commit_changed_is_a_negative_answer(repo: Path) -> None:
    code, _, err = _run(repo, "a.py", "--since", "2026-01-04")

    assert code == ExitCode.NEGATIVE
    assert "No commit in the analysis window changed 'a.py'" in err


def test_the_repository_root_is_refused(repo: Path) -> None:
    code, _, err = _run(repo, ".")

    assert code == ExitCode.CANNOT_RUN
    assert "not its root" in err
