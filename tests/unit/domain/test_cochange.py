# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Which files changed with a path, counted by fixed rules."""

from __future__ import annotations

import datetime

import pytest

from reveille.domain.cochange import LARGE_COMMIT_FILES, ChangedFiles, changed_with

pytestmark = pytest.mark.unit


def _commit(sha: str, day: int, *paths: str) -> ChangedFiles:
    when = datetime.datetime(2026, 1, day, tzinfo=datetime.UTC)
    return ChangedFiles(sha=sha, timestamp=when, paths=frozenset(paths), changed=len(set(paths)))


def test_others_are_ranked_by_shared_commits_then_by_path() -> None:
    history = [
        _commit("c3", 3, "a.py", "z.py", "b.md", "d.md"),
        _commit("c2", 2, "a.py", "z.py", "c.py"),
        _commit("c1", 1, "a.py", "c.py", "z.py"),
    ]

    answer = changed_with("a.py", history)

    assert [(f.path, f.commits) for f in answer.files] == [
        ("z.py", 3),
        ("c.py", 2),
        ("b.md", 1),
        ("d.md", 1),
    ]
    assert answer.commits == 3
    assert (answer.first_changed, answer.last_changed) == (
        datetime.date(2026, 1, 1),
        datetime.date(2026, 1, 3),
    )


def test_each_other_names_the_most_recent_commit_it_shares() -> None:
    history = [_commit("new", 2, "a.py", "b.py"), _commit("old", 1, "a.py", "b.py")]

    assert changed_with("a.py", history).files[0].last_commit == "new"


def test_a_directory_counts_nothing_inside_it_as_another_file() -> None:
    history = [_commit("c1", 1, "src/x.py", "src/sub/y.py", "srcs/z.py", "docs/x.md")]

    others = [f.path for f in changed_with("src", history).files]

    assert others == ["docs/x.md", "srcs/z.py"]


def test_a_commit_changing_more_than_the_limit_is_left_out_and_counted() -> None:
    sweep = [f"f{i}.py" for i in range(LARGE_COMMIT_FILES)]
    history = [
        _commit("big", 2, "a.py", *sweep),
        _commit("edge", 1, "a.py", *sweep[: LARGE_COMMIT_FILES - 1]),
    ]

    answer = changed_with("a.py", history)

    assert answer.commits == 2
    assert answer.large_commits == 1
    assert {f.last_commit for f in answer.files} == {"edge"}
    assert len(answer.files) == LARGE_COMMIT_FILES - 1


def test_a_path_changed_alone_has_no_others() -> None:
    answer = changed_with("a.py", [_commit("c1", 1, "a.py")])

    assert answer.files == ()
    assert answer.commits == 1
