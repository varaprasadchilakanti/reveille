# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""With a path excluded, a commit that changed no file is not counted.

Git selects commits by the files they changed, and an empty commit changed
none, so any `--exclude-path` leaves it out, even one that matches nothing.
This pins a limit `docs/USER_GUIDE.md` states, not a design; a reader that
counts such commits changes the guide and this test together.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def _commit(repo: Path, who: str, *args: str) -> None:
    subprocess.run(
        ["git", "-c", f"user.name={who}", "-c", f"user.email={who}@e.test", "commit", "-q", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.mark.parametrize(
    ("excluded", "commits", "authors"), [([], 3, 2), (["a"], 1, 1), (["zz"], 2, 1)]
)
def test_an_empty_commit_is_counted_only_with_no_path_excluded(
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
