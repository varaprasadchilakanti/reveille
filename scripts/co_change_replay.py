# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Replay a repository's history to measure co-change against a baseline (ADR 0034).

For each of the last `--commits` non-merge commits that changed 2 to 50 files, one changed file,
chosen with a fixed seed, is the question. The answer is the `--top` files that changed with it
most often in earlier commits of up to 50 files. Recall is the share of that commit's other files
the answer holds. The baseline answers with the files changed most often overall.

Usage: python3 scripts/co_change_replay.py <repository> [--commits 500] [--top 10]

Reads `git log --name-only` only. Standard library only; writes nothing.
"""

from __future__ import annotations

import argparse
import random
import subprocess
from collections import Counter, defaultdict

_LARGE = 50


def _history(repository: str) -> list[list[str]]:
    """Return each non-merge commit's changed paths, oldest first."""
    # Git from PATH, on a repository the person running this chose.
    out = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "git",
            "-C",
            repository,
            "log",
            "--no-merges",
            "--no-renames",
            "--reverse",
            "--name-only",
            "--format=%x01",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    commits = ([line for line in block.split("\n") if line] for block in out.split("\x01")[1:])
    return [paths for paths in commits if paths]


def _replay(history: list[list[str]], commits: int, top: int) -> tuple[int, dict[str, list[int]]]:
    """Replay `history`; return the commits tested and, per answer, [right, tests with any right]."""
    together: defaultdict[str, Counter[str]] = defaultdict(Counter)
    seen: Counter[str] = Counter()
    rng = random.Random(0)  # noqa: S311 - a fixed seed, so a replay can be repeated
    found = {"count": [0, 0], "jaccard": [0, 0], "baseline": [0, 0]}
    asked = tested = 0
    for index, paths in enumerate(history):
        if index >= len(history) - commits and 2 <= len(paths) <= _LARGE:
            question = rng.choice(paths)
            others = set(paths) - {question}
            if seen[question]:
                tested += 1
                asked += len(others)
                for name, answer in _answers(question, together[question], seen, top).items():
                    right = others & set(answer)
                    found[name][0] += len(right)
                    found[name][1] += bool(right)
        if len(paths) <= _LARGE:
            for path in paths:
                seen[path] += 1
                together[path].update(other for other in paths if other != path)
    for counts in found.values():
        counts.append(asked)
    return tested, found


def _answers(
    question: str, shared: Counter[str], seen: Counter[str], top: int
) -> dict[str, list[str]]:
    """Return the top files by shared count, by Jaccard similarity, and changed most overall."""
    return {
        "count": [p for p, _ in shared.most_common(top)],
        "jaccard": sorted(
            shared, key=lambda p: -shared[p] / (seen[question] + seen[p] - shared[p])
        )[:top],
        "baseline": [p for p, _ in seen.most_common(top + 1) if p != question][:top],
    }


def main() -> None:
    """Print recall for co-change by count, by Jaccard similarity, and for the baseline."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repository")
    parser.add_argument("--commits", type=int, default=500)
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()

    tested, found = _replay(_history(args.repository), args.commits, args.top)
    if not tested:
        raise SystemExit("no commit to test: the history is too short")
    print(f"{tested} commits tested")
    for name, (right, any_right, asked) in found.items():
        print(
            f"{name:9} recall@{args.top} {right / asked:.2f}, at least one right {any_right / tested:.2f}"
        )


if __name__ == "__main__":
    main()
