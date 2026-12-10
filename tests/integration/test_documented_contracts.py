# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Contracts the documentation states, each run against a real repository.

README.md, docs/USER_GUIDE.md and docs/ARCHITECTURE.md state these as facts
a reader or a program can rely on; each test here is the command that shows
one still holds.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _said(stderr: str) -> str:
    """Stderr as one line: Rich colours it on CI (GITHUB_ACTIONS) and may wrap it."""
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", stderr).replace("│", " ").split())


_IDENTITY = ("-c", "user.name=Ana", "-c", "user.email=ana@e.test")
_UNSIGNED = ("-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false")


def _git(repo: Path, *args: str, day: int = 1) -> str:
    stamp = f"2026-03-{day:02d}T10:00:00+00:00"
    env = {**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
    return subprocess.run(
        ["git", *_IDENTITY, *_UNSIGNED, *args],
        cwd=repo,
        check=True,
        env=env,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Three ordinary commits and a merge, with a tag on the second commit."""
    repo = tmp_path_factory.mktemp("contracts") / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("1\n", encoding="utf-8")
    _git(repo, "add", "-A", day=1)
    _git(repo, "commit", "-qm", "a", day=1)
    _git(repo, "switch", "-q", "-c", "side", day=2)
    (repo / "b.txt").write_text("2\n", encoding="utf-8")
    _git(repo, "add", "-A", day=2)
    _git(repo, "commit", "-qm", "b", day=2)
    _git(repo, "tag", "-a", "v1", "-m", "v1", day=2)
    _git(repo, "switch", "-q", "main", day=3)
    (repo / "a.txt").write_text("1\n3\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "c", day=3)
    _git(repo, "merge", "-q", "--no-ff", "side", "-m", "merge", day=4)
    return repo


@pytest.fixture(autouse=True)
def _scratch_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run from an empty directory, so nothing found there can change a result."""
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)


def _invoke(*args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, list(args))
    return result.exit_code, result.stdout, result.stderr


def _query_commands(repo: Path) -> dict[str, list[str]]:
    """Every command that answers with `--format json`, with the arguments it needs."""
    return {
        "generate": ["generate", "--repo", str(repo), "--deterministic", "-q", "-o", "-"],
        "summary": ["summary", "--repo", str(repo)],
        "brief": ["brief", "--repo", str(repo), "--from", "v1"],
        "state": ["state", "--repo", str(repo)],
        "who-changed": ["who-changed", "a.txt", "--repo", str(repo)],
        "repos": ["repos", str(repo.parent)],
    }


@pytest.mark.parametrize("command", ["summary", "brief", "state", "who-changed", "repos"])
def test_schema_version_is_the_first_key(repo: Path, command: str) -> None:
    """USER_GUIDE, Structured Output: the first key is `schema_version`.

    `generate` is pinned in `test_provenance.py`.
    """
    code, out, err = _invoke(*_query_commands(repo)[command], "--format", "json")

    assert code == ExitCode.SUCCESS, err
    assert next(iter(json.loads(out))) == "schema_version"


@pytest.mark.parametrize("ranking", [[], ["--ranking"]], ids=["table-order", "ranking"])
def test_every_json_contributor_carries_a_rank(repo: Path, ranking: list[str]) -> None:
    """README and USER_GUIDE: `rank` is always present, with or without `--ranking`."""
    code, out, err = _invoke(*_query_commands(repo)["generate"], "--format", "json", *ranking)

    assert code == ExitCode.SUCCESS, err
    contributors = json.loads(out)["contributors"]
    assert contributors, "no contributor, so the assertion below would be vacuous"
    assert [c["rank"] for c in contributors] == list(range(1, len(contributors) + 1))


def test_a_bare_repository_needs_output(repo: Path, tmp_path: Path) -> None:
    """USER_GUIDE, `--repo`: a bare repository's root is Git's own directory.

    Without `--output` the default report path is in it, and the run is refused
    before anything is written; with `--output` elsewhere it is written.
    """
    bare = tmp_path / "bare.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    before = sorted(p.relative_to(bare) for p in bare.rglob("*"))

    code, _, err = _invoke("generate", "--repo", str(bare), "-q")

    assert code == ExitCode.CANNOT_RUN
    assert "is inside a Git directory" in _said(err)
    assert sorted(p.relative_to(bare) for p in bare.rglob("*")) == before

    written = tmp_path / "report.html"
    code, _, err = _invoke("generate", "--repo", str(bare), "-q", "--output", str(written))

    assert code == ExitCode.SUCCESS, err
    assert written.is_file()


def test_only_generate_reads_a_discovered_config(repo: Path) -> None:
    """USER_GUIDE, TOML Configuration Reference: only `generate` reads a `reveille.toml`.

    A file that cannot be parsed is placed in the working directory: `generate`
    reads it and stops, and a command that read it would stop too.
    """
    Path("reveille.toml").write_text("[report\nthis is not TOML\n", encoding="utf-8")
    commands = _query_commands(repo)

    code, _, err = _invoke(*commands.pop("generate"))
    assert code == ExitCode.CANNOT_RUN, "the file is read by generate"
    assert "auto-discovered reveille.toml" in _said(err)

    commands["validate"] = ["validate", "--repo", str(repo)]
    for name, args in commands.items():
        code, _, err = _invoke(*args)
        assert code == ExitCode.SUCCESS, f"{name}: {err}"


@pytest.mark.parametrize("command", ["generate", "summary", "state", "validate"])
def test_a_separate_git_directory_exits_2(tmp_path: Path, command: str) -> None:
    """USER_GUIDE, Troubleshooting: "holds a Git directory but no working tree", exit 2."""
    store, work = tmp_path / "store", tmp_path / "work"
    subprocess.run(
        ["git", "init", "-q", "-b", "main", f"--separate-git-dir={store}", str(work)],
        check=True,
    )
    _git(work, "commit", "-q", "--allow-empty", "-m", "c")
    extra = ["-o", str(tmp_path / "r.html")] if command == "generate" else []

    code, _, err = _invoke(command, "--repo", str(store), *extra)

    assert code == ExitCode.CANNOT_RUN
    assert "holds a Git directory but no working tree" in _said(err)


@pytest.mark.parametrize(
    "args",
    [
        ["summary", "--format", "json", "--deterministic"],
        ["summary", "--format", "text", "--deterministic"],
        ["generate", "--format", "json", "--deterministic", "-q", "-o", "-"],
    ],
    ids=["summary-json", "summary-text", "generate-json"],
)
def test_verbose_leaves_stdout_unchanged(repo: Path, args: list[str]) -> None:
    """USER_GUIDE, `--verbose`: DEBUG diagnostics on stderr; the output is unchanged."""
    plain = _invoke(*args, "--repo", str(repo))
    verbose = _invoke(*args, "--repo", str(repo), "--verbose")

    assert plain[0] == verbose[0] == ExitCode.SUCCESS, verbose[2]
    assert "debug" in verbose[2].casefold(), (
        "--verbose wrote no diagnostics, so the test is vacuous"
    )
    assert verbose[1] == plain[1]


def test_verbose_leaves_the_report_unchanged(repo: Path, tmp_path: Path) -> None:
    """USER_GUIDE, `--verbose`: the report is unchanged, byte for byte."""
    plain, verbose = tmp_path / "plain.html", tmp_path / "verbose.html"
    base = ["generate", "--repo", str(repo), "--deterministic", "-q"]

    assert _invoke(*base, "-o", str(plain))[0] == ExitCode.SUCCESS
    assert _invoke(*base, "-o", str(verbose), "--verbose")[0] == ExitCode.SUCCESS

    assert verbose.read_bytes() == plain.read_bytes()


@pytest.mark.parametrize("output_format", ["html", "json", "csv"])
def test_generate_writes_one_file_and_no_sidecar(
    repo: Path, tmp_path: Path, output_format: str
) -> None:
    """ARCHITECTURE: a single file, no sidecar assets; the directory gains exactly one file."""
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    target = out_dir / f"report.{output_format}"

    code, _, err = _invoke(
        "generate", "--repo", str(repo), "-q", "--format", output_format, "-o", str(target)
    )

    assert code == ExitCode.SUCCESS, err
    assert [p.name for p in out_dir.iterdir()] == [target.name]


def test_the_default_report_is_the_only_new_file_in_the_working_tree(
    repo: Path, tmp_path: Path
) -> None:
    """USER_GUIDE: it writes one file, the report, into the repository root by default."""
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(repo), str(clone)], check=True)

    code, _, err = _invoke("generate", "--repo", str(clone), "-q")

    assert code == ExitCode.SUCCESS, err
    status = subprocess.run(
        ["git", "status", "--porcelain", "--ignored", "--untracked-files=all"],
        cwd=clone,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert status == "?? reveille-report.html\n"


def _report(repo: Path, tmp_path: Path) -> dict[str, Any]:
    report: dict[str, Any] = json.loads(_written(repo, tmp_path, "json"))
    return report


def test_a_person_is_shown_under_the_name_from_their_latest_commit(tmp_path: Path) -> None:
    """USER_GUIDE, Identity: one address, two names; the newer name is shown."""
    repo = tmp_path / "names"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for day, name in ((1, "Old Name"), (3, "New Name"), (2, "Middle Name")):
        _git(repo, "-c", f"user.name={name}", "commit", "-q", "--allow-empty", "-m", "x", day=day)

    (person,) = _report(repo, tmp_path)["contributors"]

    assert (person["name"], person["commit_count"]) == ("New Name", 3)


@pytest.mark.parametrize("linked", [False, True])
def test_a_mailmap_that_is_a_link_is_not_applied_and_says_so(tmp_path: Path, linked: bool) -> None:
    """USER_GUIDE, Identity: a linked `.mailmap` sets `provenance.mailmap_applied` false."""
    repo = tmp_path / "mapped"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "x")
    mailmap = "Mapped Ana <ana@e.test>\n"
    if linked:
        (tmp_path / "elsewhere").write_text(mailmap, encoding="utf-8")
        try:
            (repo / ".mailmap").symlink_to(tmp_path / "elsewhere")
        except OSError:  # Windows without the privilege to make links
            pytest.skip("cannot make a symbolic link here")
    else:
        (repo / ".mailmap").write_text(mailmap, encoding="utf-8")

    report = _report(repo, tmp_path)

    assert report["provenance"]["mailmap_applied"] is not linked
    assert report["contributors"][0]["name"] == ("Ana" if linked else "Mapped Ana")


@pytest.fixture(scope="module")
def people(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two people, each changing a file under a distinctively named directory."""
    repo = tmp_path_factory.mktemp("people") / "repo"
    (repo / "clientdir").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for day, (name, file) in enumerate(
        (("Zed Person", "zfile.txt"), ("Yan Person", "yfile.txt")), 1
    ):
        (repo / "clientdir" / file).write_text("x\n", encoding="utf-8")
        _git(repo, "add", "-A", day=day)
        identity = ("-c", f"user.name={name}", "-c", f"user.email={name[0].lower()}@e.test")
        _git(repo, *identity, "commit", "-qm", "c", day=day)
    return repo


def _written(repo: Path, tmp_path: Path, fmt: str, *args: str) -> str:
    output = tmp_path / f"r.{fmt}"
    code, _, stderr = _invoke(
        "generate", "--repo", str(repo), "--format", fmt, "-o", str(output), *args
    )
    assert code == ExitCode.SUCCESS, stderr
    return output.read_text(encoding="utf-8-sig")


def test_the_csv_is_the_contributor_table_alone(people: Path, tmp_path: Path) -> None:
    """USER_GUIDE, What the Report Contains About People: no file or directory path."""
    text = _written(people, tmp_path, "csv")

    assert "Zed Person" in text and "z@e.test" in text
    assert not any(word in text for word in ("clientdir", "zfile", "yfile"))


@pytest.mark.parametrize(("args", "paths"), [((), False), (("--area-authors",), True)])
def test_the_json_carries_directory_paths_only_with_area_authors(
    people: Path, tmp_path: Path, args: tuple[str, ...], paths: bool
) -> None:
    text = _written(people, tmp_path, "json", *args)

    assert ("clientdir" in text) is paths
    assert "zfile" not in text, "the JSON names a file"
    assert "Zed Person" in text and "y@e.test" in text


@pytest.mark.parametrize("fmt", ["text", "json", "markdown"])
def test_summary_names_nobody(people: Path, fmt: str) -> None:
    code, out, stderr = _invoke("summary", "--repo", str(people), "--format", fmt)

    assert code == ExitCode.SUCCESS, stderr
    assert not any(word in out for word in ("Zed", "Yan", "@e.test")), out
