# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Which files changed in the same commits as a path: `reveille changed-with` (ADR 0034).

Co-change, as mined from version history by Zimmermann, Weissgerber, Diehl and
Zeller ("Mining Version Histories to Guide Software Changes", ICSE 2004). It
names no one and reads no file content: only which paths each commit changed.
Changing together in the past does not show that two files depend on each other.
"""

from __future__ import annotations

import datetime
from collections.abc import Sequence
from dataclasses import dataclass

#: A commit changing more files than this is left out: a reformat, a rename sweep or
#: vendored code pairs every file with every other and says nothing about one.
LARGE_COMMIT_FILES = 50


@dataclass(frozen=True)
class ChangedFiles:
    """One commit as co-change reads it.

    Attributes:
        sha: The full commit ID.
        timestamp: When it was committed.
        paths: The paths it changed, renames read as a deletion and an addition, less
            any excluded by request.
        changed: How many paths it changed before any exclusion; what makes it large.
        boundary: Whether it is a shallow clone's oldest commit, whose parent is not
            there, so Git lists every file in its tree as changed.
    """

    sha: str
    timestamp: datetime.datetime
    paths: frozenset[str]
    changed: int
    boundary: bool = False


@dataclass(frozen=True)
class CoChange:
    """A path that changed in commits that also changed the one asked about.

    Attributes:
        path: The other path.
        commits: How many of those commits changed it.
        last_commit: The most recent such commit.
    """

    path: str
    commits: int
    last_commit: str


@dataclass(frozen=True)
class ChangedWith:
    """What changed with a path in the window.

    Attributes:
        path: The path asked about: a file, or a directory and everything in it.
        commits: Commits that changed it, those left out included.
        large_commits: Of those, how many changed more than `LARGE_COMMIT_FILES`
            files and were left out.
        boundary_commits: Of those, how many were a shallow clone's oldest commit,
            left out.
        first_changed: When the earliest of them was committed.
        last_changed: When the latest was.
        files: Every other path that changed in a commit counted, most shared
            commits first, then by path.
    """

    path: str
    commits: int
    large_commits: int
    boundary_commits: int
    first_changed: datetime.date
    last_changed: datetime.date
    files: tuple[CoChange, ...]


def _within(candidate: str, path: str) -> bool:
    """Whether `candidate` is `path` or lies in the directory `path`."""
    return candidate == path or candidate.startswith(f"{path}/")


def changed_with(path: str, history: Sequence[ChangedFiles]) -> ChangedWith:
    """State which paths changed in the commits that changed `path`.

    Args:
        path: A repository-relative file or directory, not the root.
        history: The commits that changed it, newest first; at least one.

    Returns:
        The answer. A path inside `path` is never one of the others.
    """
    boundary = [c for c in history if c.boundary]
    counted = [c for c in history if not c.boundary and c.changed <= LARGE_COMMIT_FILES]
    shared: dict[str, int] = {}
    last: dict[str, str] = {}
    for commit in counted:
        for other in commit.paths:
            if _within(other, path):
                continue
            shared[other] = shared.get(other, 0) + 1
            # Newest first, so the first commit seen is the last one.
            last.setdefault(other, commit.sha)
    days = [c.timestamp.date() for c in history]
    return ChangedWith(
        path=path,
        commits=len(history),
        large_commits=len(history) - len(counted) - len(boundary),
        boundary_commits=len(boundary),
        first_changed=min(days),
        last_changed=max(days),
        files=tuple(
            CoChange(path=p, commits=n, last_commit=last[p])
            for p, n in sorted(shared.items(), key=lambda item: (-item[1], item[0]))
        ),
    )
