"""`--exclude-author` removes a person, not one spelling of their name.

An identity is its address (ADR 0002). Ana commits as "Ana" three times and
as "Ana Silva" once, from one address. Excluding "Ana Silva" removed one
commit and left "Ana" with three, exit 0 and no warning: the one flag whose
purpose is privacy left the person in the report.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("exclude") / "repo"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    authors = [("Ana", "ana@e.test")] * 3 + [("Ana Silva", "ana@e.test"), ("Ben", "ben@e.test")]
    for day, (name, email) in enumerate(authors, start=1):
        (path / "shared.txt").write_text(f"{day}\n", encoding="utf-8")
        stamp = f"2026-03-{day:02d}T10:00:00+00:00"
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
        }
        subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=env)
        subprocess.run(["git", "commit", "-qm", f"c{day}"], cwd=path, check=True, env=env)
    return path


@pytest.fixture(autouse=True)
def _scratch_cwd(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))


def _run(*args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, list(args))
    return result.exit_code, result.stdout, result.stderr


@pytest.mark.integration
@pytest.mark.parametrize("value", ["Ana Silva", "Ana", "ANA@E.TEST"])
def test_any_one_name_or_the_address_removes_every_commit(repo: Path, value: str) -> None:
    code, out, err = _run(
        "generate", "--repo", str(repo), "--format", "json", "--exclude-author", value, "-o", "-"
    )
    assert code == ExitCode.SUCCESS, err
    payload = json.loads(out)

    assert [c["email"] for c in payload["contributors"]] == ["ben@e.test"]
    assert payload["metadata"]["total_commits"] == 1
    assert "ana@e.test" not in out.lower()
    assert "ana silva" not in out.lower()


@pytest.mark.integration
def test_who_changed_leaves_the_person_out_too(repo: Path) -> None:
    code, out, err = _run(
        "who-changed", "shared.txt", "--repo", str(repo), "--exclude-author", "Ana Silva"
    )
    assert code == ExitCode.SUCCESS, err

    assert "Ana" not in out


@pytest.mark.integration
def test_a_value_that_matches_nobody_still_warns(repo: Path) -> None:
    code, _, err = _run("summary", "--repo", str(repo), "--exclude-author", "Nobody", "--verbose")
    assert code == ExitCode.SUCCESS

    assert "matched no commits for: nobody" in err


@pytest.mark.integration
def test_one_person_under_two_names_draws_no_warning(repo: Path) -> None:
    """Ana and Ana Silva share one address: one person, nothing to narrow."""
    _, _, err = _run("summary", "--repo", str(repo), "--exclude-author", "Ana Silva")

    assert "matched 2 addresses" not in err


@pytest.mark.integration
def test_a_name_two_people_share_removes_both_and_says_so(tmp_path: Path) -> None:
    """ADR 0020: the safe direction for a privacy flag, stated, never silent."""
    path = tmp_path / "two"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    for day, email in enumerate(["alice@x.test", "alice@other.test", "bob@e.test"], start=1):
        (path / "f.txt").write_text(f"{day}\n", encoding="utf-8")
        name = "Bob" if email.startswith("bob") else "Alice"
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
        }
        subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=env)
        subprocess.run(["git", "commit", "-qm", f"c{day}"], cwd=path, check=True, env=env)

    code, out, err = _run(
        "summary", "--repo", str(path), "--exclude-author", "Alice", "--format", "json"
    )
    assert code == ExitCode.SUCCESS, err

    assert json.loads(out)["totals"]["commits"] == 1
    assert "matched 2 addresses" in err
    assert "alice@other.test, alice@x.test" in err

    code, _, err = _run(
        "generate",
        "--repo",
        str(path),
        "--exclude-author",
        "Alice",
        "--hide-emails",
        "--format",
        "json",
        "--output",
        "-",
    )
    assert code == ExitCode.SUCCESS, err
    assert "matched 2 addresses" in err
    assert "@" not in err, "--hide-emails names no address, in the warning either"


@pytest.mark.integration
def test_a_name_used_only_before_the_window_still_removes_the_person(tmp_path: Path) -> None:
    """Ana committed as "Ana" in January and as "Ana Silva" in March, from one
    address. Read from February, the name "Ana" appears in no analysed commit,
    yet it is the same person, and excluding it must remove her."""
    path = tmp_path / "early"
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    for stamp, name in (("2026-01-05", "Ana"), ("2026-03-05", "Ana Silva"), ("2026-03-06", "Ben")):
        (path / "f.txt").write_text(stamp, encoding="utf-8")
        email = "ben@e.test" if name == "Ben" else "ana@e.test"
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": f"{stamp}T10:00:00+00:00",
            "GIT_COMMITTER_DATE": f"{stamp}T10:00:00+00:00",
        }
        subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=env)
        subprocess.run(["git", "commit", "-qm", stamp], cwd=path, check=True, env=env)

    code, out, err = _run(
        "generate",
        "--repo",
        str(path),
        "--since",
        "2026-02-01",
        "--format",
        "json",
        "--exclude-author",
        "Ana",
        "-o",
        "-",
    )
    assert code == ExitCode.SUCCESS, err
    assert [c["email"] for c in json.loads(out)["contributors"]] == ["ben@e.test"]
    assert "matched no commits" not in err

    code, out, err = _run("who-changed", "f.txt", "--repo", str(path), "--exclude-author", "Ana")
    assert code == ExitCode.SUCCESS, err
    assert "Ana" not in out


@pytest.mark.integration
def test_a_name_reaches_an_address_seen_only_in_co_author_trailers(tmp_path: Path) -> None:
    """Ana is only ever a co-author, under two names; excluding one name removes
    her address, so the other name goes too (ADR 0020)."""
    repo = tmp_path / "r"
    repo.mkdir()
    run = {"cwd": repo, "check": True, "capture_output": True}
    subprocess.run(["git", "init", "-q", "-b", "main"], **run)  # type: ignore[call-overload]
    for index, trailer in enumerate(["Ana Silva <ana@e.test>", "Ana <ana@e.test>"]):
        (repo / f"f{index}.txt").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], **run)  # type: ignore[call-overload]
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Bo",
                "-c",
                "user.email=bo@e.test",
                "commit",
                "-q",
                "-m",
                f"c{index}\n\nCo-authored-by: {trailer}",
            ],
            **run,
        )  # type: ignore[call-overload]

    result = CliRunner().invoke(
        app,
        [
            "generate",
            "--repo",
            str(repo),
            "--format",
            "json",
            "--output",
            "-",
            "--exclude-author",
            "Ana Silva",
        ],
    )

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert "ana@e.test" not in result.stdout


@pytest.mark.integration
@pytest.mark.parametrize(
    "value",
    ["José Núñez ", "José  Núñez", "Jose\u0301 Nu\u0301n\u0303ez"],
)
def test_spacing_and_unicode_form_do_not_let_a_person_back_in(tmp_path: Path, value: str) -> None:
    """A trailing or doubled space, or the decomposed (NFD) form a paste can carry,
    matched nobody, and the person stayed in every output."""
    repo = tmp_path / "r"
    repo.mkdir()
    run = {"cwd": repo, "check": True, "capture_output": True}
    subprocess.run(["git", "init", "-q", "-b", "main"], **run)  # type: ignore[call-overload]
    (repo / "a.txt").write_text("a", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], **run)  # type: ignore[call-overload]
    for name, email in (("José Núñez", "jose@e.test"), ("Bo", "bo@e.test")):
        subprocess.run(
            [
                "git",
                "-c",
                f"user.name={name}",
                "-c",
                f"user.email={email}",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                name,
            ],
            **run,
        )  # type: ignore[call-overload]

    result = CliRunner().invoke(
        app,
        [
            "generate",
            "--repo",
            str(repo),
            "--format",
            "json",
            "--output",
            "-",
            "--exclude-author",
            value,
        ],
    )

    assert result.exit_code == ExitCode.SUCCESS, result.stderr
    assert "jose@e.test" not in result.stdout


@pytest.mark.integration
@pytest.mark.parametrize("output_format", ["text", "markdown", "json"])
def test_summary_says_authors_were_left_out_without_naming_them(
    repo: Path, output_format: str
) -> None:
    """A forwarded summary must not pass for one of the whole history (ADR 0021)."""
    code, out, err = _run(
        "summary", "--repo", str(repo), "--exclude-author", "Ana", "--format", output_format
    )
    assert code == ExitCode.SUCCESS, err

    if output_format == "json":
        assert json.loads(out)["repository"]["exclude_authors_count"] == 1
    else:
        assert "the commits of 1 --exclude-author value" in out
    assert "Ana" not in out


@pytest.mark.integration
@pytest.mark.parametrize("output_format", ["text", "markdown", "json"])
def test_brief_says_what_it_left_out_without_naming_anyone(repo: Path, output_format: str) -> None:
    """A brief passed on must not read as one of the whole history."""
    code, out, err = _run(
        "brief",
        "--repo",
        str(repo),
        "--since",
        "2000-01-01",
        "--exclude-author",
        "Ana",
        "--exclude-path",
        "no-such-dir",
        "--format",
        output_format,
    )
    assert code == ExitCode.SUCCESS, err

    if output_format == "json":
        repository = json.loads(out)["repository"]
        assert repository["exclude_authors_count"] == 1
        assert repository["exclude_paths"] == ["no-such-dir"]
    else:
        assert "Not counted, by request: the commits of 1 --exclude-author value; " in out
        assert "no-such-dir" in out.split("Not counted, by request:")[1]
    assert "Ana" not in out
