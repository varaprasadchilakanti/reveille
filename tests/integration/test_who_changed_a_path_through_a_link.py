# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""`who-changed` reads a path through a directory link as written, however it is given.

Git takes the part of a path inside the repository as written, so `dl/f`,
with `dl` a link to `d`, is not `d/f`. Only the directories leading to the
repository root are resolved; resolving them all answered for `d/f`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """`d/f`, `dl` a link to `d`, `self` to the root, `out` to a directory outside."""
    root = tmp_path / "r"
    (root / "d").mkdir(parents=True)
    (root / "d" / "f").write_text("f", encoding="utf-8")
    (tmp_path / "elsewhere").mkdir()
    try:
        (root / "dl").symlink_to("d", target_is_directory=True)
        (root / "self").symlink_to(".", target_is_directory=True)
        (root / "out").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    except OSError:  # Windows without the privilege to make links
        pytest.skip("cannot make a symbolic link here")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "a"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    return root


@pytest.fixture
def plain(tmp_path: Path) -> Path:
    """`d/f` with no link, so the `..` cases run where links cannot be made."""
    root = tmp_path / "r"
    (root / "d").mkdir(parents=True)
    (root / "d" / "f").write_text("f", encoding="utf-8")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.name=A", "-c", "user.email=a@e.test", "commit", "-qm", "a"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    return root


def _answer(path: str, repo: Path) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["who-changed", path, "--repo", str(repo)])
    return result.exit_code, result.stdout + result.stderr


@pytest.mark.parametrize("inside", ["dl/f", "out/x", "self/d/f", "d/f", "dl", "."])
def test_an_absolute_path_is_answered_as_the_relative_one(repo: Path, inside: str) -> None:
    relative = _answer(inside, repo)
    absolute = _answer(str(repo / inside), repo)

    assert absolute[0] == relative[0], (relative, absolute)
    assert absolute[1].replace(str(repo / inside), inside) == relative[1], (relative, absolute)


@pytest.mark.parametrize("inside", ["dl/f", "out/x", "self/d/f"])
def test_a_path_from_a_subdirectory_is_answered_as_from_the_root(
    repo: Path, inside: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from_root = _answer(inside, repo)
    monkeypatch.chdir(repo / "d")

    from_below = _answer(f"../{inside}", repo)

    assert from_below[0] == from_root[0], (from_root, from_below)
    assert from_below[1].replace(f"../{inside}", inside) == from_root[1], (from_root, from_below)


def test_a_link_loop_above_the_repository_is_refused(repo: Path, tmp_path: Path) -> None:
    loop = tmp_path / "loop"
    loop.symlink_to(loop)

    code, out = _answer(str(loop / "x"), repo)

    assert code == ExitCode.CANNOT_RUN, out
    assert "outside the repository" in out, out


def test_a_path_through_a_link_to_the_repository_is_inside_it(repo: Path, tmp_path: Path) -> None:
    (tmp_path / "via").symlink_to(repo, target_is_directory=True)

    code, out = _answer(str(tmp_path / "via" / "d" / "f"), repo)

    assert code == ExitCode.SUCCESS, out
    assert out.startswith("d/f: "), out


@pytest.mark.parametrize("written", ["d/../d/f", "./d/f", "d//f"])
def test_dot_dot_inside_the_repository_is_taken_by_name(plain: Path, written: str) -> None:
    code, text = _answer(written, plain)

    assert (code, text.replace(written, "d/f")) == _answer("d/f", plain)


def test_dot_dot_after_a_link_is_taken_by_name(repo: Path) -> None:
    """As Git takes it: `dl/../d/f` is `d/f`, whatever `dl` links to."""
    code, text = _answer("dl/../d/f", repo)

    assert (code, text.replace("dl/../d/f", "d/f")) == _answer("d/f", repo)


@pytest.mark.parametrize("written", ["..", "d/../..", "../r/d/f"])
def test_a_path_that_climbs_out_is_refused(plain: Path, written: str) -> None:
    code, text = _answer(written, plain)

    assert code == ExitCode.CANNOT_RUN
    assert "climbs out of the repository" in text


@pytest.mark.parametrize(
    ("written", "answered"),
    [("../d/f", "d/f"), ("f", "d/f"), ("../../r/d/f", None), ("../..", None)],
)
def test_from_a_subdirectory_dot_dot_is_taken_from_the_root(
    plain: Path, monkeypatch: pytest.MonkeyPatch, written: str, answered: str | None
) -> None:
    """As Git does: run in `r/d`, `../../r/d/f` is outside the repository."""
    expected = None if answered is None else _answer(answered, plain)  # from outside it
    monkeypatch.chdir(plain / "d")
    code, text = _answer(written, plain)

    if expected is None:
        assert code == ExitCode.CANNOT_RUN
        assert "climbs out of the repository" in text
    else:
        assert (code, text) == expected
