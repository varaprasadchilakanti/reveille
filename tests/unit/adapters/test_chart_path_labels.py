# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A path in a chart is shown as the path it is: spaces at its ends and its controls stay visible."""

from __future__ import annotations

import json

import pytest

from reveille.adapters.renderer import _build_extension_chart, _build_hotspot_chart
from reveille.domain.models import FileStats

pytestmark = pytest.mark.unit


def _stats(path: str, lines: int) -> FileStats:
    return FileStats(path=path, commits=1, lines_added=lines, lines_deleted=0)


def _labels(chart: str, axis: str) -> list[str]:
    trace = json.loads(chart)["data"][0]
    return [str(label) for label in trace[axis]]


def test_paths_differing_only_by_a_space_at_an_end_are_three_bars() -> None:
    files = [_stats("lead", 30), _stats(" lead", 20), _stats("lead ", 10)]

    labels = _labels(_build_hotspot_chart(files), "y")

    assert sorted(labels) == sorted(["lead", "' lead'", "'lead '"])


def test_a_tab_and_a_line_break_in_a_path_show_as_escapes() -> None:
    files = [_stats("a\tb", 30), _stats("a\nb", 20), _stats("a\rb", 10)]

    labels = _labels(_build_hotspot_chart(files), "y")

    assert sorted(labels) == sorted(["a\\tb", "a\\nb", "a\\rb"])


def test_markup_in_a_path_is_still_text() -> None:
    labels = _labels(_build_hotspot_chart([_stats("<b>x</b> ", 5)]), "y")

    assert labels == ["'&lt;b&gt;x&lt;/b&gt; '"]


def test_an_extension_with_a_trailing_space_is_its_own_slice() -> None:
    files = [_stats("a.md", 30), _stats("b.md ", 20)]

    labels = _labels(_build_extension_chart(files), "x")

    assert len(labels) == len(set(labels)) == 2, labels


@pytest.mark.parametrize(
    "pair",
    [
        ("a\tb", "a\\tb"),
        ("n\nx", "n\\nx"),
        (" lead", "' lead'"),
        ("z\u200bz", "z\\u200bz"),
        ("d\x7fd", "d\\u007fd"),
        ("a<b", "a&lt;b"),
        ("a&b", "a&amp;b"),
    ],
    ids=["tab", "line feed", "quote", "invisible", "control", "markup", "entity"],
)
def test_a_path_and_one_spelling_its_escape_stay_two_bars(pair: tuple[str, str]) -> None:
    labels = _labels(_build_hotspot_chart([_stats(pair[0], 20), _stats(pair[1], 10)]), "y")

    assert len(set(labels)) == 2, labels
