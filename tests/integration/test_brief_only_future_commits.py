# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`brief` with every commit dated after today says so, as `summary` does."""

from __future__ import annotations

import datetime
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


def test_the_negative_answer_names_the_commits_dated_after_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2090-01-01T00:00:00Z")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2090-01-01T00:00:00Z")
    identity = ["-c", "user.name=A", "-c", "user.email=a@e.test"]
    subprocess.run(
        ["git", *identity, "commit", "-q", "--allow-empty", "-m", "later"], cwd=tmp_path, check=True
    )

    result = CliRunner().invoke(app, ["brief", "--repo", str(tmp_path), "--since", "2000-01-01"])

    assert result.exit_code == ExitCode.NEGATIVE, result.stderr
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    assert (
        f"No commits since 2000-01-01. 1 commit is dated after {today}; "
        "pass --until with a later date to count it."
    ) in result.stderr
