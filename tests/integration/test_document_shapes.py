# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Each JSON document's shape is recorded under its version, so a change of shape needs a bump.

The guide's rule for `schema_version`: a removal or a rename is a major bump, an added field a
minor one. `capabilities_version` versions the capabilities document by the same rule. A shape is
the set of key paths (`provenance.filters.min_commits`, `contributors[].name`) in a document read
from a repository whose history fills every list of objects in the document. A list or value
left empty or null there is named in `_LEFT_EMPTY`, with what it holds when filled.

To change a shape: bump the version, then record the shape this test prints under the new
version in `document_shapes.json`. The earlier versions stay, and are checked against the rule.
"""

from __future__ import annotations

import itertools
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from reveille.capabilities import CAPABILITIES_VERSION
from reveille.cli import app
from reveille.domain.models import SCHEMA_VERSION

pytestmark = pytest.mark.integration

SHAPES = Path(__file__).with_name("document_shapes.json")


def _paths(value: Any, prefix: str = "") -> set[str]:
    """Return every key path in a JSON value; list items share one `[]` path."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else key
            found |= {path} | _paths(item, path)
    elif isinstance(value, list):
        for item in value:
            found |= _paths(item, f"{prefix}[]")
    return found


#: Values the fixture leaves empty or null. Each holds strings or a scalar when filled, so
#: filling it adds no key path; a list of objects left empty would hide its keys.
_LEFT_EMPTY = {
    "generate": {
        "areas[].listed_automated_accounts",  # filled in one area, empty in the other
        "provenance.filters.exclude_paths",  # strings
        "provenance.filters.exclude_commits",  # strings
        "provenance.filters.requested_branch",  # a string
        "provenance.filters.requested_since",  # a date string
        "provenance.filters.requested_until",  # a date string
        "provenance.limit",  # a number
    },
    "summary": {"repository.exclude_paths", "repository.exclude_commits"},  # strings
    "brief": {
        "active_again.list",  # area names
        "repository.exclude_paths",  # strings
    },
    "state": {
        "conflicted.list",  # paths
        "filters_not_run",  # filter names
        "operation_in_progress",  # a string
    },
    "who-changed": set(),
    "changed-with": set(),
    "repos": {"repositories[].reason", "repositories[].worktree_of"},  # strings
    "capabilities": set(),
}


def _unfilled(value: Any, prefix: str = "") -> set[str]:
    """Return the key paths whose value is null, or an empty list or object."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else key
            if item is None or item == [] or item == {}:
                found.add(path)
            found |= _unfilled(item, path)
    elif isinstance(value, list):
        for item in value:
            found |= _unfilled(item, f"{prefix}[]")
    return found


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _bump_needed(recorded: set[str], current: set[str]) -> str | None:
    """Return the bump a change from `recorded` to `current` needs, or None if it is the same."""
    if recorded - current:
        return "major"
    if current - recorded:
        return "minor"
    return None


def _bump_made(earlier: str, later: str) -> str:
    old, new = _version_key(earlier), _version_key(later)
    return "major" if new[0] > old[0] else "minor"


def _git(repo: Path, *args: str, name: str = "Ana", email: str = "ana@e.test") -> None:
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
    }
    subprocess.run(["git", *args], cwd=repo, check=True, env=env, capture_output=True)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _documents(root: Path) -> dict[str, dict[str, Any]]:
    """Every JSON document, read from one repository with authors, co-authors, a bot and a tag."""
    repo = root / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _write(repo / "src" / "a.py", "1\n")
    _write(repo / "docs" / "d.md", "1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "a\n\nCo-authored-by: Bo <bo@e.test>")
    first = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    _write(repo / "src" / "a.py", "1\n2\n")
    _git(repo, "commit", "-qam", "b", name="Ben", email="ben@e.test")
    _write(repo / "src" / "a.py", "1\n2\n3\n")
    _write(repo / "src" / "b.py", "1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "c", name="dependabot[bot]", email="bot@e.test")
    # An upstream branch, so `state` reports how far `main` is from it.
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "config", "remote.origin.url", "../nowhere")
    _git(repo, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    _git(repo, "config", "branch.main.remote", "origin")
    _git(repo, "config", "branch.main.merge", "refs/heads/main")
    _git(repo, "update-ref", "refs/tags/v1", "HEAD")
    _write(repo / "src" / "c.py", "1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "d")
    # A working tree with something in each list `state` reports.
    _write(repo / "staged.txt", "s\n")
    _git(repo, "add", "staged.txt")
    _write(repo / "src" / "a.py", "changed\n")
    _write(repo / "untracked.txt", "u\n")
    (repo / "docs" / "d.md").unlink()
    _git(repo, "mv", "src/b.py", "src/b2.py")

    commands = {
        "generate": [
            "generate",
            "--repo",
            str(repo),
            "--format",
            "json",
            "--output",
            "-",
            "--ranking",
            "--area-authors",
            "--deterministic",
        ],
        "summary": ["summary", "--repo", str(repo), "--format", "json"],
        "brief": ["brief", "--repo", str(repo), "--from", first, "--format", "json"],
        "state": ["state", "--repo", str(repo), "--format", "json"],
        "who-changed": ["who-changed", "src/a.py", "--repo", str(repo), "--format", "json"],
        "changed-with": ["changed-with", "src/a.py", "--repo", str(repo), "--format", "json"],
        "repos": ["repos", str(root), "--format", "json"],
        "capabilities": ["capabilities", "--format", "json"],
    }
    documents = {}
    for name, args in commands.items():
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, (name, result.stderr)
        documents[name] = json.loads(result.stdout)
    return documents


@pytest.fixture(scope="module")
def documents(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    return _documents(tmp_path_factory.mktemp("shapes"))


@pytest.fixture(scope="module")
def recorded() -> dict[str, dict[str, dict[str, list[str]]]]:
    loaded: dict[str, dict[str, dict[str, list[str]]]] = json.loads(
        SHAPES.read_text(encoding="utf-8")
    )
    return loaded


def _version_of(name: str, document: dict[str, Any]) -> tuple[str, str]:
    if name == "capabilities":
        return "capabilities_version", str(document["capabilities_version"])
    return "schema_version", str(document["schema_version"])


def test_every_document_carries_the_version_in_the_code(
    documents: dict[str, dict[str, Any]],
) -> None:
    for name, document in documents.items():
        kind, version = _version_of(name, document)
        expected = CAPABILITIES_VERSION if kind == "capabilities_version" else SCHEMA_VERSION
        assert version == expected, name


def test_the_fixture_leaves_empty_only_what_holds_no_keys(
    documents: dict[str, dict[str, Any]],
) -> None:
    unfilled = {name: _unfilled(document) for name, document in documents.items()}

    assert unfilled == _LEFT_EMPTY


def test_every_document_has_the_shape_its_version_records(
    documents: dict[str, dict[str, Any]],
    recorded: dict[str, dict[str, dict[str, list[str]]]],
) -> None:
    problems = []
    for name, document in documents.items():
        kind, version = _version_of(name, document)
        current = _paths(document)
        shapes = recorded[kind].get(version)
        if shapes is None or name not in shapes:
            problems.append(f"{name}: no shape recorded under {kind} {version}")
            continue
        bump = _bump_needed(set(shapes[name]), current)
        if bump is not None:
            removed = sorted(set(shapes[name]) - current)
            added = sorted(current - set(shapes[name]))
            problems.append(
                f"{name} changed shape under {kind} {version}, which needs a {bump} bump: "
                f"removed {removed}, added {added}"
            )
    current_shapes = {name: sorted(_paths(document)) for name, document in documents.items()}
    assert not problems, (
        "\n".join(problems) + "\nCurrent shapes:\n" + json.dumps(current_shapes, indent=1)
    )


def _rule_breaks(versions: dict[str, dict[str, list[str]]]) -> list[str]:
    """Return each step between recorded versions whose bump does not match its changes."""
    breaks = []
    ordered = sorted(versions, key=_version_key)
    for earlier, later in itertools.pairwise(ordered):
        needed = {
            _bump_needed(set(versions[earlier].get(name, [])), set(shape))
            for name, shape in versions[later].items()
        }
        needed |= {"major" for name in versions[earlier] if name not in versions[later]}
        strongest = "major" if "major" in needed else "minor" if "minor" in needed else None
        if strongest is None:
            breaks.append(f"{later} records the same shapes as {earlier}")
        elif _bump_made(earlier, later) != strongest:
            breaks.append(
                f"{earlier} to {later} is a {_bump_made(earlier, later)} bump; "
                f"its changes need a {strongest} one"
            )
    return breaks


def test_each_recorded_version_follows_the_bump_rule(
    recorded: dict[str, dict[str, dict[str, list[str]]]],
) -> None:
    for kind, versions in recorded.items():
        assert _rule_breaks(versions) == [], kind


@pytest.mark.parametrize(
    ("versions", "breaks"),
    [
        ({"1.0": {"d": ["a"]}, "1.1": {"d": ["a", "b"]}}, 0),
        ({"1.0": {"d": ["a", "b"]}, "2.0": {"d": ["a"]}}, 0),
        ({"1.0": {"d": ["a", "b"]}, "1.1": {"d": ["a"]}}, 1),
        ({"1.0": {"d": ["a"]}, "2.0": {"d": ["a", "b"]}}, 1),
        ({"1.0": {"d": ["a"]}, "1.1": {"d": ["a"]}}, 1),
        ({"1.0": {"d": ["a"], "e": ["x"]}, "1.1": {"d": ["a", "b"]}}, 1),
    ],
    ids=[
        "minor-adds",
        "major-removes",
        "minor-removes",
        "major-only-adds",
        "no-change",
        "doc-gone",
    ],
)
def test_a_step_between_versions_is_checked(
    versions: dict[str, dict[str, list[str]]], breaks: int
) -> None:
    assert len(_rule_breaks(versions)) == breaks


@pytest.mark.parametrize(
    ("recorded_shape", "current", "bump"),
    [
        ({"a", "a.b"}, {"a", "a.b"}, None),
        ({"a", "a.b"}, {"a", "a.b", "a.c"}, "minor"),
        ({"a", "a.b"}, {"a"}, "major"),
        ({"a", "a.b"}, {"a", "a.c"}, "major"),
    ],
    ids=["same", "added", "removed", "renamed"],
)
def test_the_bump_rule(recorded_shape: set[str], current: set[str], bump: str | None) -> None:
    assert _bump_needed(recorded_shape, current) == bump
