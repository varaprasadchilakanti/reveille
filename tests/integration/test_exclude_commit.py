# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A commit excluded by its ID is in no figure: not its count, author, lines or co-author."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.adapters.git_reader import GitReader
from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, who: str, name: str, text: str, message: str) -> str:
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", name)
    _git(
        repo,
        *("-c", f"user.name={who}", "-c", f"user.email={who}@e.test"),
        *("commit", "-q", "-m", message),
    )
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    """Two ordinary commits by A, then a reformat by R with a co-author; returns its ID."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "A", "a.py", "x = 1\n", "one")
    _commit(tmp_path, "A", "b.py", "y = 2\n", "two")
    reformat = _commit(
        tmp_path, "R", "a.py", "x = 1\n" * 50, "reformat\n\nCo-authored-by: Cy <cy@e.test>"
    )
    return tmp_path, reformat


def _generate(repo: Path, *args: str) -> dict[str, object]:
    result = CliRunner().invoke(
        app, ["generate", "--repo", str(repo), *args, "--format", "json", "--output", "-"]
    )
    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    document: dict[str, object] = json.loads(result.stdout)
    return document


def test_the_excluded_commit_leaves_every_figure(repo: tuple[Path, str]) -> None:
    path, reformat = repo

    kept = _generate(path)
    dropped = _generate(path, "--exclude-commit", reformat)

    assert kept["metadata"]["total_commits"] == 3  # type: ignore[index]
    assert dropped["metadata"]["total_commits"] == 2  # type: ignore[index]
    names = {c["name"] for c in dropped["contributors"]}  # type: ignore[union-attr]
    assert names == {"A"}, "the reformat's author and co-author leave with it"
    assert not dropped["co_authors_only"]
    churn = sum(c["lines_added"] for c in dropped["contributors"])  # type: ignore[union-attr]
    assert churn == 2, "the reformat's 49 added lines are not counted"
    provenance = dropped["provenance"]
    assert provenance["filters"]["exclude_commits"] == [reformat]  # type: ignore[index]
    assert provenance["commits_excluded_by_id"] == 1  # type: ignore[index]


def test_a_list_file_reads_as_git_reads_ignore_revs(repo: tuple[Path, str]) -> None:
    path, reformat = repo
    listed = path / ".git-blame-ignore-revs"
    other = "0" * 40
    listed.write_text(f"# formatting\n\n{reformat.upper()}  # black\n{other}\n", encoding="utf-8")

    result = CliRunner().invoke(
        app,
        ["summary", "--repo", str(path), "--exclude-commits-file", str(listed)],
    )

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert "2 commits by 1 author" in result.stdout
    assert "Not counted, by request: 1 commit of 2 listed commit IDs" in result.stdout
    assert "or not in this history" in result.stdout, "the zero ID names no commit"


def test_the_toml_key_excludes_the_commit(repo: tuple[Path, str]) -> None:
    path, reformat = repo
    (path / "reveille.toml").write_text(
        f'[filters]\nexclude_commits = ["{reformat}"]\n', encoding="utf-8"
    )

    document = _generate(path, "--config", str(path / "reveille.toml"))

    assert document["metadata"]["total_commits"] == 2  # type: ignore[index]


@pytest.mark.parametrize(
    ("value", "reason"),
    [("abc1234", "full 40-character commit ID"), ("g" * 40, "full 40-character commit ID")],
)
def test_an_id_that_is_not_full_is_refused(repo: tuple[Path, str], value: str, reason: str) -> None:
    path, _ = repo

    result = CliRunner().invoke(app, ["summary", "--repo", str(path), "--exclude-commit", value])

    assert result.exit_code == ExitCode.CANNOT_RUN
    assert reason in result.stderr


def test_a_bad_line_in_the_list_file_is_named(repo: tuple[Path, str]) -> None:
    path, _ = repo
    listed = path / "revs"
    listed.write_text("# ok\nHEAD~1\n", encoding="utf-8")

    result = CliRunner().invoke(
        app, ["summary", "--repo", str(path), "--exclude-commits-file", str(listed)]
    )

    assert result.exit_code == ExitCode.CANNOT_RUN
    assert "line 2" in result.stderr and "'HEAD~1'" in result.stderr


def test_only_excluded_commits_left_says_to_remove_a_commit_exclusion(
    repo: tuple[Path, str],
) -> None:
    path, _ = repo
    every = _git(path, "rev-list", "HEAD").split()
    options = [part for sha in every for part in ("--exclude-commit", sha)]

    result = CliRunner().invoke(app, ["summary", "--repo", str(path), *options])

    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    assert "Try removing a commit exclusion." in result.stderr


def test_a_missing_list_file_cannot_run(repo: tuple[Path, str]) -> None:
    path, _ = repo

    result = CliRunner().invoke(
        app, ["summary", "--repo", str(path), "--exclude-commits-file", str(path / "absent")]
    )

    assert result.exit_code == ExitCode.CANNOT_RUN
    assert "cannot read the commit list" in result.stderr


def test_an_id_given_twice_is_recorded_once(repo: tuple[Path, str]) -> None:
    path, reformat = repo

    document = _generate(path, "--exclude-commit", reformat, "--exclude-commit", reformat.upper())

    assert document["provenance"]["filters"]["exclude_commits"] == [reformat]  # type: ignore[index]


def test_the_excluded_commit_leaves_file_and_area_figures(repo: tuple[Path, str]) -> None:
    path, reformat = repo
    reader = GitReader(path)

    reader.read_commits(None, None, None, [], area_depth=1, exclude_commits={reformat})

    files = {stats.path: stats for stats in reader.file_stats}
    assert (files["a.py"].commits, files["a.py"].lines_added) == (1, 1)
    areas = {area.area: area for area in reader.area_activity}
    # Every file is at the root, so the one area holds every counted commit.
    assert areas["(root)"].commits == 2
    assert set(areas["(root)"].authors) == {"a@e.test"}


def test_a_listed_commit_dated_after_today_is_counted_as_listed(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "A", "a.py", "x = 1\n", "one")
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "a.py")
    future = {
        "GIT_AUTHOR_DATE": "2099-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2099-01-01T00:00:00Z",
    }
    subprocess.run(
        ["git", "-c", "user.name=F", "-c", "user.email=f@e.test", "commit", "-q", "-m", "late"],
        cwd=tmp_path,
        check=True,
        env={**os.environ, **future},
    )
    late = _git(tmp_path, "rev-parse", "HEAD")

    result = CliRunner().invoke(app, ["summary", "--repo", str(tmp_path), "--exclude-commit", late])

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert "dated after" not in result.stdout + result.stderr
    assert "Not counted, by request: 1 listed commit." in result.stdout


def test_the_html_and_markdown_say_what_was_left_out(repo: tuple[Path, str]) -> None:
    path, reformat = repo
    other = "0" * 40
    html = path.parent / "r.html"

    written = CliRunner().invoke(
        app,
        [
            *("generate", "--repo", str(path), "--output", str(html)),
            *("--exclude-commit", reformat, "--exclude-commit", other),
        ],
    )
    markdown = CliRunner().invoke(
        app,
        ["summary", "--repo", str(path), "--exclude-commit", reformat, "--format", "markdown"],
    )

    assert written.exit_code == ExitCode.SUCCESS, written.stderr
    text = " ".join(html.read_text(encoding="utf-8").split())
    assert "Commits not counted, by ID:</strong> 1 of 2 listed, as requested" in text
    assert markdown.exit_code == ExitCode.SUCCESS, markdown.stderr
    assert "- Not counted, by request: 1 listed commit." in markdown.stdout
