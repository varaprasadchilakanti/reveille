# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Every Git call reads metadata only, and runs with fetching and transports off.

Reveille says it reads a commit's object name, author, timestamp and
Co-authored-by trailers, and per file the path and line counts: no other part
of a message, no notes, no diff content. A stand-in `git` earlier on PATH
records each call, then runs the real one. Each command is run once, and every
recorded call must be a read whose output cannot carry a message or content.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter

import pytest

from tests.installed import installed_command

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="the stand-in git is a script with a shebang"),
]

# The settings Reveille pins with `-c` on every call (git_reader.py `_git`). Any
# other `-c`, such as `log.showSignature=true`, could make an allowed call print more.
_PINNED = {
    "core.bigFileThreshold=512m",
    "core.fsmonitor=false",
    "core.quotePath=true",
    "diff.algorithm=myers",
    f"diff.orderFile={os.devnull}",
    "diff.renames=true",
    "i18n.logOutputEncoding=UTF-8",
    "log.follow=false",
    "log.mailmap=false",
    "log.showRoot=true",
    "log.showSignature=false",
    "mailmap.blob=",
    "mailmap.file=",
    "status.submoduleSummary=false",
    "trailer.separators=:",
}

# Each subcommand Reveille runs, and every option it may pass. Closed: an option
# not listed, such as `--grep`, `-S`, `-U1` or `--check`, is refused until it is
# added here on purpose. Options ending in `=` take any value.
_OPTIONS = {
    "cat-file": {"-s", "blob"},
    "check-ignore": {"--no-index", "-q"},
    "config": {
        "--file",
        "--get",
        "--get-regexp",
        "--no-includes",
        "--show-origin",
        "--show-scope",
        "-z",
    },
    "describe": {"--abbrev=", "--tags"},
    "for-each-ref": {"--count=", "--merged="},
    "log": {
        "--before=",
        "--full-history",
        "--name-only",
        "--name-status",
        "--no-merges",
        "--no-renames",
        "--no-walk=unsorted",
        "--numstat",
        "--since-as-filter=",
        "--stdin",
        "--walk-reflogs",
        "-1",
        "-z",
    },
    "ls-tree": {"--full-tree", "-z"},
    "merge-base": {"--is-ancestor"},
    "rev-list": {
        "--before=",
        "--count",
        "--full-history",
        "--max-count=",
        "--merges",
        "--no-merges",
        "--since-as-filter=",
        "-1",
    },
    "rev-parse": {
        "--absolute-git-dir",
        "--git-common-dir",
        "--git-dir",
        "--is-shallow-repository",
        "--quiet",
        "--show-object-format",
        "--show-toplevel",
        "--verify",
    },
    "show-ref": {"--quiet", "--verify"},
    "status": {
        "--branch",
        "--ignore-submodules=all",
        "--porcelain=v2",
        "--untracked-files=normal",
        "-z",
    },
    "symbolic-ref": {"--quiet"},
    "version": set(),
    "worktree": {"--porcelain", "-z"},
}

# Every format Reveille asks for: object names, author name and address, commit
# time, refs, separators and the Co-authored-by trailer. Exact strings, so a
# named format such as `raw` or a repository's `pretty.<alias>` is refused.
_FORMATS = {
    "--format=\x1e%H\x1f%an\x1f%ae\x1f%ct\x1f%H",
    "--format=%(committerdate:unix)%00%(refname)",
    "--format=%(objectname)%00%(*objectname)%00%(refname:strip=2)",
    "--format=%(objecttype)%00%(*objecttype)%00%(refname)",
    "--format=%(refname)",
    "--format=%(trailers:key=Co-authored-by,valueonly,unfold,separator=%x1f)",
    "--format=%H",
    "--format=%H\x1f%(trailers:key=Co-authored-by,valueonly,unfold,separator=%x1f)",
    "--format=%ae",
    "--format=%an%x1f%ae",
    "--format=%ct",
}
# `last_changes_before` heads each commit with a fresh random marker.
_MARKED_FORMAT = re.compile(r"--format=%x01[0-9a-f]{32}%H %ct")

_WRAPPER = """#!{python}
import json, os, sys
with open({log!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps({{
        "argv": sys.argv[1:],
        "parent": os.getppid(),
        "lazy": os.environ.get("GIT_NO_LAZY_FETCH"),
        "protocol": os.environ.get("GIT_ALLOW_PROTOCOL"),
        "env_config": [k for k in os.environ if k in ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT")],
    }}) + "\\n")
os.execv({git!r}, ["git", *sys.argv[1:]])
"""


def _subcommand(argv: list[str]) -> tuple[str | None, list[str], list[str]]:
    """Return the subcommand, its arguments, and the `-c` settings before it."""
    settings: list[str] = []
    i = 0
    while i < len(argv) and argv[i] in ("-c", "-C"):
        if argv[i] == "-c":
            settings.append(argv[i + 1])
        i += 2
    if i < len(argv) and argv[i].startswith("-"):
        return f"global option {argv[i]}", argv[i + 1 :], settings
    return (argv[i], argv[i + 1 :], settings) if i < len(argv) else (None, [], settings)


def _options(rest: list[str]) -> list[str]:
    """Return the options before `--end-of-options` or `--`."""
    head = []
    for arg in rest:
        if arg in ("--end-of-options", "--"):
            break
        if arg.startswith("-"):
            head.append(arg)
    return head


def _why_arguments_are_not_a_read(sub: str, rest: list[str]) -> str | None:
    """Check the subcommands whose plain arguments matter: each must only read."""
    if sub == "cat-file" and rest not in (["-s", "HEAD:.mailmap"], ["blob", "HEAD:.mailmap"]):
        return "cat-file reads something other than the committed .mailmap"
    if sub == "config" and not {"--get", "--get-regexp"} & set(rest):
        return "config without --get or --get-regexp can write"
    if sub == "config" and "--file" in rest:
        # A repository's own config file; any other file would be read and printed.
        named = rest[rest.index("--file") + 1] if rest.index("--file") + 1 < len(rest) else ""
        if not named.endswith(("/config", "/config.worktree")):
            return f"config --file {named!r} is not a repository's config"
    if sub == "worktree" and sorted(rest) != ["--porcelain", "-z", "list"]:
        return "worktree does more than list"
    if sub == "symbolic-ref" and rest != ["--quiet", "HEAD"]:
        return "symbolic-ref does more than read HEAD"
    return None


def why_not_metadata(argv: list[str]) -> str | None:
    """Say why a Git call could read a message or content, or return None."""
    sub, rest, settings = _subcommand(argv)
    if unpinned := sorted(set(settings) - _PINNED):
        return f"-c {unpinned} is not a pinned setting"
    if sub not in _OPTIONS:
        return f"{sub!r} is not a metadata read"
    if (why := _why_arguments_are_not_a_read(sub, rest)) is not None:
        return why
    formats = [a for a in _options(rest) if a.startswith(("--format", "--pretty", "--oneline"))]
    if sub == "log" and len(formats) != 1:
        return "log needs exactly one --format, or it prints each message"
    for spec in formats:
        if spec not in _FORMATS and not _MARKED_FORMAT.fullmatch(spec):
            return f"format {spec!r} is not one Reveille documents"
    allowed = _OPTIONS[sub]
    for option in _options(rest):
        if option in formats:
            continue
        name = option.split("=", 1)[0] + "=" if "=" in option else option
        if option not in allowed and name not in allowed:
            return f"option {option!r} is not one Reveille passes to {sub}"
    return None


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> list[dict[str, object]]:
    """Run every command against a repository whose messages carry markers."""
    command = installed_command()
    if command is None:
        pytest.skip("no installed reveille command")
    real_git = shutil.which("git")
    assert real_git is not None
    root = tmp_path_factory.mktemp("reads")
    repo, bindir, log = root / "repos" / "repo", root / "bin", root / "calls.jsonl"
    bindir.mkdir()
    (bindir / "git").write_text(
        _WRAPPER.format(python=sys.executable, log=str(log), git=real_git), encoding="utf-8"
    )
    (bindir / "git").chmod(0o755)

    def git(*args: str) -> None:
        subprocess.run(
            [real_git, "-c", "user.name=Ana", "-c", "user.email=ana@e.test", *args],
            cwd=repo,
            check=True,
            capture_output=True,
        )

    repo.mkdir(parents=True)
    git("init", "-q", "-b", "main")
    (repo / "src").mkdir()
    (repo / "src" / "a.txt").write_text("1\n", encoding="utf-8")
    (repo / ".mailmap").write_text("Ana <ana@e.test> <old@e.test>\n", encoding="utf-8")
    git("add", "-A")
    git(
        "commit",
        "-q",
        "-m",
        "SUBJECT-MARKER\n\nBODY-MARKER\n\nCo-authored-by: Bo <bo@e.test>",
    )
    git("tag", "v1")
    git("notes", "add", "-m", "NOTE-MARKER")
    (repo / "src" / "a.txt").write_text("2\n", encoding="utf-8")
    git("commit", "-qam", "SECOND-SUBJECT-MARKER")
    # An empty commit: with a path excluded it is found and read by hash.
    git("commit", "-q", "--allow-empty", "-m", "EMPTY-MARKER\n\nCo-authored-by: Bo <bo@e.test>")
    # A repository quiet for years: `repos` asks only for its last commit's date.
    old = root / "repos" / "old"
    old.mkdir()
    dated = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2001-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2001-01-01T00:00:00Z",
    }
    for args in (
        ["init", "-q", "-b", "main"],
        ["commit", "-q", "--allow-empty", "-m", "OLD-MARKER"],
    ):
        subprocess.run(
            [real_git, "-c", "user.name=Ana", "-c", "user.email=ana@e.test", *args],
            cwd=old,
            env=dated,
            check=True,
            capture_output=True,
        )
    # A repository with no commit: the negative answer explains why.
    empty = root / "empty"
    empty.mkdir()
    subprocess.run(
        [real_git, "init", "-q", "-b", "main"], cwd=empty, check=True, capture_output=True
    )

    env = {**os.environ, "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"}
    runs = [
        ["generate", "-o", str(root / "r.html")],
        ["generate", "--format", "json", "--ranking", "--area-authors", "-o", str(root / "r.json")],
        ["generate", "--format", "csv", "-o", str(root / "r.csv")],
        # Exclusions read every alias's commits across all history.
        ["summary", "--exclude-author", "bo@e.test", "--exclude-path", "b.txt"],
        ["summary", "--format", "json"],
        ["state", "--format", "json"],
        ["brief", "--format", "json"],
        ["brief", "--from", "v1", "--format", "json"],
        ["who-changed", "src/a.txt", "--format", "json"],
        ["brief", "--until", "2099-12-31", "--format", "json"],
        ["brief", "--since", "2000-01-01", "--format", "json"],
        # A ref the user names reaches Git through --branch.
        ["generate", "--branch", "main", "--format", "json", "-o", str(root / "b.json")],
        ["summary", "--branch", "v1"],
        ["validate"],
    ]
    # A path no commit changed: the negative answer asks whether it ever was.
    negative = [["who-changed", "src/never.txt", "--format", "json"]]
    outputs = []
    for args in runs + negative:
        result = subprocess.run(
            [str(command), *args], cwd=repo, env=env, capture_output=True, text=True
        )
        assert result.returncode == (1 if args in negative else 0), (args, result.stderr)
        outputs.append(result.stdout)
    result = subprocess.run(
        [str(command), "repos", str(repo.parent), "--format", "json"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    outputs.append(result.stdout)
    result = subprocess.run(
        [str(command), "validate"], cwd=empty, env=env, capture_output=True, text=True
    )
    assert result.returncode == 1, result.stderr
    for written in ("r.html", "r.json", "r.csv"):
        outputs.append((root / written).read_text(encoding="utf-8"))
    for text in outputs:
        for marker in (
            "SUBJECT-MARKER",
            "BODY-MARKER",
            "NOTE-MARKER",
            "OLD-MARKER",
            "EMPTY-MARKER",
        ):
            assert marker not in text
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_the_stand_in_sees_the_reads(recorded: list[dict[str, object]]) -> None:
    """Positive control: the calls went through the stand-in, history included."""
    subcommands = {_subcommand(list(call["argv"]))[0] for call in recorded}  # type: ignore[call-overload]
    assert {"log", "rev-parse"} <= subcommands


def test_no_call_reads_a_message_or_content(recorded: list[dict[str, object]]) -> None:
    """Every call is a metadata read; none prints a message, notes or a diff."""
    refused = {
        " ".join(call["argv"]): why  # type: ignore[arg-type]
        for call in recorded
        if (why := why_not_metadata(list(call["argv"]))) is not None  # type: ignore[call-overload]
    }
    assert refused == {}


def test_no_call_takes_config_from_the_environment(recorded: list[dict[str, object]]) -> None:
    """Config passed in the environment would skip the check on `-c` settings."""
    assert [c["argv"] for c in recorded if c["env_config"]] == []


def test_every_call_runs_with_fetching_and_transports_off(
    recorded: list[dict[str, object]],
) -> None:
    """GIT_NO_LAZY_FETCH and an empty GIT_ALLOW_PROTOCOL reach every Git child.

    GitPython runs a bare `git version` twice when it is imported, before
    Reveille sets anything; it names no repository. Reveille's own version check
    must carry both, so a third bare call in one process fails.
    """
    unset = [c for c in recorded if c["lazy"] != "1" or c["protocol"] != ""]
    open_calls = [" ".join(c["argv"]) for c in unset if c["argv"] != ["version"]]  # type: ignore[arg-type]
    per_process = Counter(c["parent"] for c in unset if c["argv"] == ["version"])
    assert open_calls == []
    assert max(per_process.values(), default=0) <= 2, per_process
    assert any(c["argv"] != ["version"] for c in recorded)


# Arguments Reveille writes itself, never taken from the repository or the user.
_FIXED = {"HEAD", "refs/heads", "refs/tags", "refs/replace/", "refs/stash", "list"}
_SHA = re.compile(r"[0-9a-f]{40}")


def why_a_ref_is_exposed(argv: list[str]) -> str | None:
    """Say why a revision could be read as an option (SECURITY.md threat model), or None.

    Every revision comes after `--end-of-options`, except in `rev-parse --verify`,
    and in `merge-base`, which takes SHAs only. A name beginning with `-` looks
    like an option here; it is refused before Git runs
    (`test_security.py::test_branch_beginning_with_a_dash_is_refused`).
    Revisions given on standard input are SHAs Reveille read, and are not seen.
    """
    sub, rest, _ = _subcommand(argv)
    if sub == "show-ref":
        refs = [a for a in rest if not a.startswith("-")]
        return None if all(r.startswith("refs/") for r in refs) else f"show-ref {refs!r}"
    if sub in ("config", "status", "worktree", "symbolic-ref", "cat-file", "version"):
        return None
    before: list[str] = []
    for arg in rest:
        if arg in ("--end-of-options", "--"):
            break
        if not arg.startswith("-") and arg not in _FIXED:
            before.append(arg)
    if not before or (sub == "rev-parse" and "--verify" in rest):
        return None
    if sub == "merge-base" and all(_SHA.fullmatch(a) for a in before):
        return None
    return f"{before!r} precede --end-of-options"


def test_each_revision_follows_end_of_options(recorded: list[dict[str, object]]) -> None:
    """A ref name reaches Git only where it cannot be read as an option."""
    exposed = {
        " ".join(call["argv"]): why  # type: ignore[arg-type]
        for call in recorded
        if (why := why_a_ref_is_exposed(list(call["argv"]))) is not None  # type: ignore[call-overload]
    }
    assert exposed == {}


@pytest.mark.parametrize(
    "argv",
    [
        ["log", "--format=%H", "main", "--"],
        ["rev-list", "--count", "v1"],
        ["merge-base", "--is-ancestor", "main", "v1"],
        ["describe", "--tags", "--abbrev=0", "v1"],
        ["show-ref", "--verify", "--quiet", "main"],
    ],
)
def test_the_ref_check_refuses_an_exposed_revision(argv: list[str]) -> None:
    """The check is not vacuous: each of these is refused."""
    assert why_a_ref_is_exposed(argv) is not None


@pytest.mark.parametrize(
    "argv",
    [
        ["log", "-1", "--format=%B"],
        ["log", "-1", "--format=%H%x1f%s"],
        ["-c", "log.follow=false", "log", "--format=%H", "-p"],
        ["log", "--numstat"],
        ["log", "--format=%H", "--show-notes"],
        ["log", "--pretty=fuller"],
        ["show", "HEAD"],
        ["cat-file", "-p", "HEAD"],
        ["cat-file", "blob", "HEAD:secret.txt"],
        ["for-each-ref", "--format=%(contents)"],
        ["rev-list", "--header", "HEAD"],
        ["grep", "password"],
        ["log", "--format=%ae", "--grep=.", "-S."],
        ["log", "--format=raw"],
        ["log", "--format=%H", "--format=raw"],
        ["log", "--format=%H", "-U1"],
        ["log", "--format=%H", "--unified=1"],
        ["log", "--format=%H", "-L1,1:a.txt"],
        ["log", "--format=%H", "--check"],
        ["rev-list", "--pretty", "HEAD"],
        ["rev-list", "--format=medium", "HEAD"],
        ["-c", "log.showSignature=true", "log", "--format=%H"],
        ["-c", "pretty.x=%B", "log", "--format=%H"],
        ["--no-replace-objects", "log", "--format=%H"],
        ["config", "user.name", "x"],
        ["worktree", "add", "../x"],
        ["symbolic-ref", "HEAD", "refs/heads/x"],
        ["config", "--file", "x.ini", "--get-regexp", "."],
        ["-C", "/etc", "config", "--file", "passwd", "--get", "x"],
    ],
)
def test_the_check_refuses_a_read_of_a_message_or_content(argv: list[str]) -> None:
    """The check is not vacuous: each of these is refused."""
    assert why_not_metadata(argv) is not None


def test_the_check_accepts_what_reveille_documents() -> None:
    """A history read with numstat and the documented format is allowed."""
    assert (
        why_not_metadata(
            [
                "-c",
                "log.follow=false",
                "log",
                "--no-merges",
                "--numstat",
                "--format=\x1e%H\x1f%an\x1f%ae\x1f%ct\x1f%H",
            ]
        )
        is None
    )
