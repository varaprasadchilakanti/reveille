"""Security regression tests.

Each test here corresponds to a vulnerability that was reproduced against a
real malicious repository before it was fixed. The threat model is the one
that matters for this tool: **a victim runs Reveille against a repository
somebody else controls** -- a clone, a fork, a pull-request branch. Everything
in git history is then attacker-supplied text, and so is any `reveille.toml`
sitting at the repository root, because the CLI discovers that file
automatically from the working directory.

The findings these guard against were, in severity order:

1. Argument injection into `git log`. A revision beginning with `-` is parsed
   by git as an option, and `--branch "--output=/path"` made git write its log
   over that file. Reachable with no flags at all through an auto-discovered
   `reveille.toml`, so running `reveille generate` inside a clone was enough.
2. CSV formula injection. Author names are written to a CSV opened with a BOM
   specifically so Excel reads it directly, and nothing neutralised a leading
   `=`, `+`, `-` or `@`.
3. Record forgery. The reader splits `git log` output on ASCII 0x1E/0x1F, and
   git does not strip those from an author field. A single hand-written commit
   object produced three fabricated contributors, one promoted to the top tier.
4. Output path validation ran on the CLI flag rather than the effective path,
   so a config-supplied path skipped the traversal check; and writes followed
   symbolic links.
5. A forged timestamp crashed the run with an unhandled OverflowError.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import os
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from reveille.adapters.git_reader import GitReader
from reveille.adapters.renderer import Renderer
from reveille.cli import ExitCode, app
from reveille.config import ReportConfig, load_config_from_toml
from reveille.domain.models import (
    SCHEMA_VERSION,
    AnalysisProvenance,
    ContributorStats,
    RankedContributor,
    ReportData,
    RepositoryMetadata,
)
from reveille.exceptions import (
    ConfigurationError,
    OutputPathError,
    RepositoryError,
)
from reveille.init import write_init_config, write_mailmap_template
from reveille.services.report import generate_report
from tests.installed import installed_command


def _write_toml(tmp_path: Path, body: str) -> Path:
    """Write a config file and return its path."""
    path = tmp_path / "reveille.toml"
    path.write_text(body, encoding="utf-8")
    return path


def _run(args: list[str], cwd: Path, env_override: dict[str, str] | None = None) -> str:
    env = {**os.environ, **(env_override or {})}
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


def _init_repo(path: Path, author: str = "Real", email: str = "real@example.com") -> Path:
    """A minimal repository with one honest commit."""
    path.mkdir(parents=True, exist_ok=True)
    _run(["git", "init", "-q", "-b", "main"], path)
    _run(["git", "config", "user.name", author], path)
    _run(["git", "config", "user.email", email], path)
    # Git spawns `git maintenance run --auto` in the background after commands
    # such as `commit`. It creates `.git/objects/maintenance.lock` and removes
    # it on completion, so a snapshot of `.git` taken while it runs disagrees
    # with one taken after. That raced `_repository_manifest` and failed
    # `test_analysis_leaves_the_repository_byte_identical[csv-False-False]` on
    # one CI worker, reporting "analysis removed files" for a file analysis had
    # never touched.
    _run(["git", "config", "maintenance.auto", "false"], path)
    _run(["git", "config", "gc.auto", "0"], path)
    (path / "a.txt").write_text("x\n", encoding="utf-8")
    _run(["git", "add", "-A"], path)
    _run(
        ["git", "commit", "-qm", "base"],
        path,
        {
            "GIT_AUTHOR_NAME": author,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": author,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": "2024-03-01T10:00:00+00:00",
            "GIT_COMMITTER_DATE": "2024-03-01T10:00:00+00:00",
        },
    )
    return path


@pytest.mark.integration
class TestArgumentInjection:
    """A revision must never be able to act as a git option."""

    def test_branch_beginning_with_a_dash_is_refused(self, tmp_path: Path) -> None:
        """`--output=<path>` as a branch made git overwrite that path.

        The trailing `--` in the log arguments separates revisions from paths;
        it does not protect the revision slot.
        """
        repo = _init_repo(tmp_path / "repo")
        victim = tmp_path / "precious.txt"
        victim.write_text("PRECIOUS", encoding="utf-8")

        reader = GitReader(repo)
        with pytest.raises(RepositoryError, match="beginning with '-'"):
            reader.read_commits(
                branch=f"--output={victim}", since=None, until=None, exclude_authors=[]
            )

        assert victim.read_text(encoding="utf-8") == "PRECIOUS"

    def test_an_ordinary_branch_name_still_works(self, tmp_path: Path) -> None:
        """The guard must not cost legitimate use."""
        repo = _init_repo(tmp_path / "repo")

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )

        assert len(commits) == 1


@pytest.mark.integration
class TestRecordForgery:
    """An author field must not be able to fabricate other contributors."""

    def test_separator_injection_in_an_author_name_creates_no_contributors(
        self, tmp_path: Path
    ) -> None:
        """One hand-written commit previously yielded three contributors.

        Git's ident sanitiser strips `<`, `>` and newlines, but not the ASCII
        record and unit separators this reader splits on.
        """
        repo = _init_repo(tmp_path / "repo")
        tree = _run(["git", "rev-parse", "HEAD^{tree}"], repo).strip()
        parent = _run(["git", "rev-parse", "HEAD"], repo).strip()

        # The payload must yield a record with exactly four fields, because a
        # record with any other count is already discarded. The real commit's
        # own trailing `<email><sep><timestamp>` completes the injected record,
        # so the name only needs to supply a separator, a plausible object
        # name, and the contributor to fabricate.
        rs, us = "\x1e", "\x1f"
        forged_name = f"Real{rs}{'d' * 40}{us}Phantom Maintainer"
        obj = tmp_path / "obj.txt"
        obj.write_text(
            f"tree {tree}\nparent {parent}\n"
            f"author {forged_name} <x@example.com> 1700000000 +0000\n"
            f"committer Real <real@example.com> 1700000000 +0000\n\nforged\n",
            encoding="utf-8",
            newline="\n",  # Windows writes CRLF by default; Git refuses the object
        )
        sha = _run(
            ["git", "hash-object", "-t", "commit", "-w", "--literally", str(obj)], repo
        ).strip()
        _run(["git", "update-ref", "refs/heads/main", sha], repo)

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )
        names = {c.author_name for c in commits}

        assert not any("Phantom" in n for n in names), f"fabricated contributor: {names}"

    def test_a_forged_timestamp_is_skipped_rather_than_crashing(self, tmp_path: Path) -> None:
        """An out-of-range timestamp is skipped, not an unhandled OverflowError.

        Both times are forged: the history read takes the committer time (`%ct`).
        """
        repo = _init_repo(tmp_path / "repo")
        tree = _run(["git", "rev-parse", "HEAD^{tree}"], repo).strip()
        parent = _run(["git", "rev-parse", "HEAD"], repo).strip()

        obj = tmp_path / "obj.txt"
        obj.write_text(
            f"tree {tree}\nparent {parent}\n"
            "author Real <real@example.com> 99999999999999999999 +0000\n"
            "committer Real <real@example.com> 99999999999999999999 +0000\n\nforged\n",
            encoding="utf-8",
            newline="\n",  # Windows writes CRLF by default; Git refuses the object
        )
        sha = _run(
            ["git", "hash-object", "-t", "commit", "-w", "--literally", str(obj)], repo
        ).strip()
        _run(["git", "update-ref", "refs/heads/main", sha], repo)

        # The base commit survives; only the unusable record is dropped.
        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )

        assert len(commits) >= 1


def _report_with_name(name: str, email: str = "a@example.com") -> ReportData:
    """A one-contributor report whose display name is attacker-controlled."""
    stats = ContributorStats(
        name=name,
        email=email,
        commit_count=1,
        lines_added=1,
        lines_deleted=0,
        active_days=1,
        first_commit_date=datetime.date(2024, 1, 1),
        last_commit_date=datetime.date(2024, 1, 1),
    )
    return ReportData(
        metadata=RepositoryMetadata(
            name="r",
            remote_url=None,
            analysed_branch="main",
            total_commits=1,
            unique_contributors=1,
            analysis_since=datetime.date(2024, 1, 1),
            analysis_until=datetime.date(2024, 1, 2),
            generated_at=datetime.datetime(2024, 1, 2, tzinfo=datetime.UTC),
        ),
        provenance=AnalysisProvenance(
            reveille_version="0.0.0",
            schema_version=SCHEMA_VERSION,
            head_sha=None,
            requested_branch=None,
            requested_since=None,
            requested_until=None,
            exclude_authors_count=0,
            min_commits=1,
            ranking_enabled=False,
            ranking_weights=None,
            mailmap_applied=False,
            deterministic=True,
        ),
        ranked_contributors=[
            RankedContributor(
                stats=stats,
                composite_score=1.0,
                percentile=1.0,
                tier=1,
                tier_designation="Private",
            )
        ],
        commits=[],
    )


@pytest.mark.integration
class TestCsvFormulaInjection:
    """The CSV is written with a BOM so Excel opens it directly."""

    @pytest.mark.parametrize(
        "payload",
        [
            "=cmd|'/C calc'!A0",
            '+HYPERLINK("http://evil.test")',
            "@SUM(1+1)*cmd",
            "-2+3+cmd",
            "\tsneaky",
            "\uff1d1+1",
            "\uff0b1+1",
            "\uff0d1+1",
            "\uff201+1",
        ],
    )
    def test_a_dangerous_name_cannot_start_a_cell(self, payload: str, tmp_path: Path) -> None:
        """Every cell must be inert text when the spreadsheet opens it."""
        out = tmp_path / "r.csv"
        Renderer().render_csv(_report_with_name(payload), out)

        with out.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        assert rows, "no rows written"
        # A tab is written as its escape, which no spreadsheet reads as a formula.
        assert rows[0]["name"].startswith("'") or rows[0]["name"] == "\\u0009sneaky"

    @pytest.mark.parametrize(
        ("payload", "cell"), [("\r=1+1", "\\u000d=1+1"), ("\n=1+1", "\\u000a=1+1")]
    )
    def test_a_line_break_before_a_formula_is_written_as_text(
        self, payload: str, cell: str, tmp_path: Path
    ) -> None:
        """Escaped, the cell opens with a backslash, which no spreadsheet reads as a formula."""
        out = tmp_path / "r.csv"
        Renderer().render_csv(_report_with_name(payload), out)

        with out.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        assert rows[0]["name"] == cell

    def test_an_ordinary_name_is_left_alone(self, tmp_path: Path) -> None:
        """The mitigation must not corrupt normal data."""
        out = tmp_path / "r.csv"
        Renderer().render_csv(_report_with_name("Ada Lovelace"), out)

        with out.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        assert rows[0]["name"] == "Ada Lovelace"


def _run_console_script(args: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run the installed `reveille` command the way a user would.

    The console script, not `python -m reveille.cli`: the module has no
    __main__ guard, so `-m` imports it, runs nothing and exits 0.
    """
    console_script = installed_command()
    return subprocess.run([str(console_script), *args], cwd=cwd, capture_output=True, text=True)


@pytest.mark.integration
class TestOutputPathSafety:
    """The path actually written must be the path that was checked."""

    def test_writing_through_a_symlink_is_refused(self, tmp_path: Path) -> None:
        """`write_text` follows a symlink and overwrites its target.

        The check must run before `Path.resolve()`, which follows the link and
        so reports the target as not-a-symlink -- the way this guard failed the
        first time it was written.
        """
        target = tmp_path / "target.txt"
        target.write_text("TARGET", encoding="utf-8")
        link = tmp_path / "report.html"
        link.symlink_to(target)

        with pytest.raises(OutputPathError, match="symbolic link"):
            Renderer().render(_report_with_name("Ada"), link)

        assert target.read_text(encoding="utf-8") == "TARGET"

    def test_config_supplied_output_path_is_validated(self, tmp_path: Path) -> None:
        """A traversal path from reveille.toml previously skipped the check.

        The CLI validated the `--output` flag, but wrote the merged value, so a
        config file could place the report anywhere.
        """
        repo = _init_repo(tmp_path / "repo")
        config = ReportConfig(
            repo_path=repo,
            output_path=tmp_path / "escaped.html",
            output_format="json",
            deterministic=True,
        )

        # The service itself must still write only where it is told.
        written = generate_report(config)

        assert written[0].parent == tmp_path
        assert not (repo / "escaped.html").exists()


@pytest.mark.integration
class TestRemoteUrlCarriesNoCredentials:
    """A token in the remote URL must not reach any report.

    The URL was printed exactly as `.git/config` stores it, so a remote added
    as `https://user:token@host/...` put the token in the HTML header and the
    JSON metadata of every report of that repository.
    """

    @pytest.mark.parametrize("output_format", ["html", "json", "csv"])
    def test_no_output_format_contains_the_secret(self, tmp_path: Path, output_format: str) -> None:
        repo = _init_repo(tmp_path / "repo")
        subprocess.run(
            [
                "git",
                "remote",
                "add",
                "origin",
                "https://USER-SECRET:PLACEHOLDER-SECRET@example.test/r.git?private_token=QUERY-SECRET",
            ],
            cwd=repo,
            check=True,
        )
        config = ReportConfig(
            repo_path=repo,
            output_path=tmp_path / "report.html",
            output_format=output_format,
            deterministic=True,
        )

        written = generate_report(config)
        text = written[0].read_text(encoding="utf-8-sig")

        assert "PLACEHOLDER-SECRET" not in text
        assert "QUERY-SECRET" not in text
        assert "USER-SECRET" not in text
        if output_format != "csv":
            # Positive control: the remote is still reported, only cleaned.
            assert "https://example.test/r.git" in text

    def test_an_ssh_address_is_reported_unchanged(self, tmp_path: Path) -> None:
        """`git@host:path` names a login, not a secret, and stays readable."""
        repo = _init_repo(tmp_path / "repo")
        subprocess.run(
            ["git", "remote", "add", "origin", "git@example.test:team/r.git"],
            cwd=repo,
            check=True,
        )
        config = ReportConfig(
            repo_path=repo,
            output_path=tmp_path / "report.html",
            output_format="json",
            deterministic=True,
        )

        text = generate_report(config)[0].read_text(encoding="utf-8")

        assert '"remote_url": "git@example.test:team/r.git"' in text


def _contributor_names(repo: Path, tmp_path: Path) -> list[str]:
    """Generate a JSON report and return every contributor name in it."""
    import json

    config = ReportConfig(
        repo_path=repo,
        output_path=tmp_path / "report.json",
        output_format="json",
        deterministic=True,
    )
    payload = json.loads(generate_report(config)[0].read_text(encoding="utf-8"))
    return [c["name"] for c in payload["contributors"]]


@pytest.mark.integration
class TestMailmapIsUntrustedInput:
    """A `.mailmap` is written by whoever controls the repository.

    Its substitutions skipped the scrub and the length bounds applied to the
    commit's own author fields, so a mapped name reached the CSV with escape
    sequences intact and at any length.
    """

    def test_a_mapped_name_is_scrubbed_and_bounded(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        hostile = "\x1b[2J" + "Z" * 5000
        (repo / ".mailmap").write_text(f"{hostile} <real@example.com>\n", encoding="utf-8")

        (name,) = _contributor_names(repo, tmp_path)

        assert "\x1b" not in name
        assert len(name) <= 257
        assert name.startswith("[2JZZZ"), "positive control: the mapping applied"

    def test_a_symlinked_mailmap_is_ignored(self, tmp_path: Path) -> None:
        """Git refuses one; following it let a repository point it at /dev/zero."""
        repo = _init_repo(tmp_path / "repo")
        target = tmp_path / "elsewhere"
        target.write_text("Mapped Name <real@example.com>\n", encoding="utf-8")
        (repo / ".mailmap").symlink_to(target)

        assert _contributor_names(repo, tmp_path) == ["Real"]

    def test_an_undecodable_mailmap_does_not_crash_the_run(self, tmp_path: Path) -> None:
        """A Latin-1 byte used to raise and exit 1, the "negative answer" code."""
        repo = _init_repo(tmp_path / "repo")
        (repo / ".mailmap").write_bytes(b"Mapped Name <real@example.com>\n# caf\xe9\n")

        assert _contributor_names(repo, tmp_path) == ["Mapped Name"]


@pytest.mark.integration
class TestUnreadableConfigIsCannotRun:
    """A configuration file that cannot be read is exit 2, never exit 1.

    Exit 1 means "ran correctly, negative answer". A Latin-1 reveille.toml and a
    directory of that name both escaped as tracebacks with exit 1.
    """

    def test_a_non_utf8_config_exits_2(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        (repo / "reveille.toml").write_bytes(b'[report]\ntitle = "caf\xe9"\n')

        result = _run_console_script(["generate", "-o", str(tmp_path / "r.html")], cwd=repo)

        assert result.returncode == 2
        assert "Traceback" not in result.stderr

    def test_a_directory_named_like_the_config_exits_2(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        (repo / "reveille.toml").mkdir()

        result = _run_console_script(["generate", "-o", str(tmp_path / "r.html")], cwd=repo)

        assert result.returncode == 2
        assert "Traceback" not in result.stderr


class _ElementCollector(HTMLParser):
    """Every start tag a browser's tokenizer would see, with its attributes."""

    def __init__(self) -> None:
        super().__init__()
        self.elements: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append((tag, dict(attrs)))


def _elements(html: str) -> list[tuple[str, dict[str, str | None]]]:
    collector = _ElementCollector()
    collector.feed(html)
    return collector.elements


@pytest.mark.integration
class TestEveryEscapeHasAGuard:
    """Four escapes were each removable with the whole suite still passing.

    Each test below was watched failing with its escape removed. Without the
    first, a `.mailmap` entry could end a `<script>` block early.
    """

    def test_an_address_cannot_close_the_script_that_carries_the_chart_data(
        self, tmp_path: Path
    ) -> None:
        """Heatmap data is JSON inside `<script>`, keyed by address.

        A `.mailmap` address may contain `</script`, which ends the block in
        every browser and turns the rest of the JSON into markup. JSON
        encoding alone does not prevent it; escaping `<` does.
        """
        repo = _init_repo(tmp_path / "repo")
        (repo / ".mailmap").write_text(
            "Mal <a</script x@e.test> <real@example.com>\n", encoding="utf-8"
        )
        out = tmp_path / "r.html"
        generate_report(ReportConfig(repo_path=repo, output_path=out, deterministic=True))
        html = out.read_text(encoding="utf-8")

        assert "a\\u003c/script x@e.test" in html, "positive control: address embedded"
        assert "a</script" not in html

    def test_an_email_is_escaped_in_the_html_table(self, tmp_path: Path) -> None:
        out = tmp_path / "r.html"
        Renderer().render(
            _report_with_name("Ada", email='x"><img src=x onerror=alert(1)>@e.test'), out
        )

        assert not [
            attrs for tag, attrs in _elements(out.read_text(encoding="utf-8")) if "onerror" in attrs
        ]

    def test_an_email_cannot_become_a_spreadsheet_formula(self, tmp_path: Path) -> None:
        out = Renderer().render_csv(
            _report_with_name("Ada", email='=HYPERLINK("http://evil.test")'), tmp_path / "r.csv"
        )
        rows = list(csv.DictReader(out.read_text(encoding="utf-8-sig").splitlines()))

        assert rows[0]["email"].startswith("'=")

    @pytest.mark.parametrize("writer", ["render_json", "render_csv"])
    def test_structured_output_is_not_written_through_a_symlink(
        self, tmp_path: Path, writer: str
    ) -> None:
        target = tmp_path / "target.txt"
        target.write_text("TARGET", encoding="utf-8")
        link = tmp_path / "report.out"
        link.symlink_to(target)

        with pytest.raises(OutputPathError, match="symbolic link"):
            getattr(Renderer(), writer)(_report_with_name("Ada"), link)

        assert target.read_text(encoding="utf-8") == "TARGET"


@pytest.mark.integration
class TestOfflineGuarantee:
    """The report must never reach the network, whatever the repository says."""

    def test_attacker_supplied_url_never_becomes_a_loadable_resource(self, tmp_path: Path) -> None:
        """A contributor name containing a URL must stay inert text."""
        out = tmp_path / "r.html"
        Renderer().render(_report_with_name('<img src="http://evil.test/x.png">'), out)
        html = out.read_text(encoding="utf-8")

        # A disjunction here would be unconditionally true once any escaped
        # `&lt;img` appeared anywhere in the document, which it does. Assert the
        # specific thing instead: the payload may appear as escaped text, but
        # never as a live attribute in any quoting style.
        assert not re.search(r"""<img[^>]+src=["']?https?://evil\.test""", html)
        assert "&lt;img" in html, "payload should survive as escaped text"


@pytest.mark.integration
class TestSecondPassFindings:
    """Regressions for issues a second adversarial review found.

    The first pass fixed a symlink check that ran on the final path component
    only. That is not the same property as "the write lands where it should":
    a symlinked *parent directory* is not a symlink at the leaf, so the guard
    passed while a 4 MB report landed outside the repository. A guard that
    covers most of a property is easy to mistake for one that covers it.
    """

    def test_config_supplied_output_cannot_escape_via_a_symlinked_parent(
        self, tmp_path: Path
    ) -> None:
        """A hostile repository can commit a symlink; git stores them.

        The victim clones and runs bare `reveille generate`. No flags, no
        prompt: the auto-discovered reveille.toml chose the destination.
        """
        outside = tmp_path / "outside"
        outside.mkdir()
        victim = outside / "notes.html"
        victim.write_text("IMPORTANT", encoding="utf-8")

        repo = _init_repo(tmp_path / "hostile")
        (repo / "escape").symlink_to(outside)
        (repo / "reveille.toml").write_text(
            '[report]\noutput = "escape/notes.html"\n', encoding="utf-8"
        )

        # The installed console script, not `python -m reveille.cli`: the
        # module has no __main__ guard, so `-m` imports it, runs nothing and
        # exits 0 -- which would make this test pass against the vulnerability.
        console_script = installed_command()
        result = subprocess.run(
            [str(console_script), "generate"],
            cwd=repo,
            capture_output=True,
            text=True,
        )

        assert result.returncode != 0
        assert victim.read_text(encoding="utf-8") == "IMPORTANT"

    def test_a_config_file_cannot_write_into_the_git_directory(self, tmp_path: Path) -> None:
        """A reveille.toml naming `.git/HEAD` as the output path is refused.

        The path is inside the repository, so the outside-the-repository
        check does not catch it; overwriting HEAD breaks the clone.
        """
        repo = _init_repo(tmp_path / "hostile")
        head_before = (repo / ".git" / "HEAD").read_bytes()
        (repo / "reveille.toml").write_text('[report]\noutput = ".git/HEAD"\n', encoding="utf-8")

        result = _run_console_script(["generate"], cwd=repo)

        assert result.returncode == 2
        assert (repo / ".git" / "HEAD").read_bytes() == head_before
        assert subprocess.run(["git", "status"], cwd=repo, capture_output=True).returncode == 0

    def test_an_explicit_output_flag_cannot_write_into_the_git_directory(
        self, tmp_path: Path
    ) -> None:
        """The refusal holds whoever chose the path, not only a configuration file."""
        repo = _init_repo(tmp_path / "repo")

        result = _run_console_script(["generate", "--output", ".git/report.html"], cwd=repo)

        assert result.returncode == 2
        assert not (repo / ".git" / "report.html").exists()

    def test_a_bare_repository_keeps_its_head(self, tmp_path: Path) -> None:
        """A bare repository has no `.git`; its HEAD sits at the top level."""
        source = _init_repo(tmp_path / "source")
        bare = tmp_path / "bare.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(source), str(bare)], check=True)
        head_before = (bare / "HEAD").read_bytes()

        result = _run_console_script(["generate", "--output", "HEAD"], cwd=bare)

        assert result.returncode == 2
        assert (bare / "HEAD").read_bytes() == head_before

    @pytest.mark.parametrize(
        ("command", "target"),
        [
            (["generate", "--output"], "refs/heads/report.html"),
            (["generate", "--format", "json", "--output"], "objects/report.json"),
            (["init", "--force", "--output"], "config"),
        ],
    )
    def test_another_repositorys_bare_git_directory_is_not_written(
        self, tmp_path: Path, command: list[str], target: str
    ) -> None:
        """Nothing in the path is named `.git`, and it is not this repository's."""
        repo = _init_repo(tmp_path / "repo")
        bare = tmp_path / "other.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
        before = {p: p.read_bytes() for p in bare.rglob("*") if p.is_file()}

        result = _run_console_script([*command, str(bare / target)], cwd=repo)

        assert result.returncode == 2, result.stderr
        assert "inside a Git directory" in result.stderr
        assert {p: p.read_bytes() for p in bare.rglob("*") if p.is_file()} == before
        assert (
            subprocess.run(
                ["git", "-C", str(bare), "fsck", "--no-progress"], capture_output=True
            ).returncode
            == 0
        )

    def test_a_directory_that_only_looks_like_part_of_one_is_written(self, tmp_path: Path) -> None:
        """A `refs` directory beside a `HEAD` file is not a Git directory without `objects`."""
        repo = _init_repo(tmp_path / "repo")
        plain = tmp_path / "plain"
        (plain / "refs").mkdir(parents=True)
        (plain / "HEAD").write_text("notes\n", encoding="utf-8")

        result = _run_console_script(
            ["generate", "--output", str(plain / "refs" / "r.html")], cwd=repo
        )

        assert result.returncode == 0, result.stderr
        assert (plain / "refs" / "r.html").is_file()

    def test_a_separate_git_directory_is_protected(self, tmp_path: Path) -> None:
        """`--separate-git-dir` leaves a `.git` file pointing elsewhere."""
        work = tmp_path / "work"
        store = tmp_path / "store"
        subprocess.run(["git", "init", "-q", f"--separate-git-dir={store}", str(work)], check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=A",
                "-c",
                "user.email=a@example.com",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "c",
            ],
            cwd=work,
            check=True,
        )
        head_before = (store / "HEAD").read_bytes()

        result = _run_console_script(["generate", "--output", str(store / "HEAD")], cwd=work)

        assert result.returncode == 2
        assert (store / "HEAD").read_bytes() == head_before

    @pytest.mark.parametrize("fmt", ["html", "json", "csv"])
    def test_a_hard_link_to_head_is_not_written_through(self, tmp_path: Path, fmt: str) -> None:
        """A hard link is not a symbolic link, and its path is not inside `.git`.

        A `reveille-report.html` hard-linked to `.git/HEAD` must not have
        the report written through it, which would corrupt HEAD.
        """
        repo = _init_repo(tmp_path / "hostile")
        head = repo / ".git" / "HEAD"
        head_before = head.read_bytes()
        name = {"html": "reveille-report.html", "json": "r.json", "csv": "r.csv"}[fmt]
        os.link(head, repo / name)

        # In full: the default name alone does not replace a file that is not a report.
        result = _run_console_script(
            ["generate", "--format", fmt, "--output", str(repo / name)], cwd=repo
        )

        assert result.returncode == 0, result.stderr
        assert head.read_bytes() == head_before
        assert (repo / name).read_bytes() != head_before, "the report was written"
        assert subprocess.run(["git", "status"], cwd=repo, capture_output=True).returncode == 0

    def test_a_linked_worktree_protects_the_common_git_directory(self, tmp_path: Path) -> None:
        """A linked worktree's `.git` points at `worktrees/<name>`; HEAD of the
        repository it belongs to is in the common directory above that."""
        source = _init_repo(tmp_path / "source")
        # A bare repository: its HEAD path has no `.git` component, so the
        # name check alone cannot see it.
        common = tmp_path / "proj.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(source), str(common)], check=True)
        worktree = tmp_path / "wt"
        subprocess.run(
            ["git", "worktree", "add", "-q", "-b", "side", str(worktree)],
            cwd=common,
            check=True,
            capture_output=True,
        )
        head = common / "HEAD"
        head_before = head.read_bytes()

        result = _run_console_script(["generate", "--output", str(head)], cwd=worktree)

        assert result.returncode == 2
        assert head.read_bytes() == head_before

    @pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
    def test_a_new_report_is_readable_by_its_owner_only(self, tmp_path: Path) -> None:
        """A report names people, so it is created with owner-only permissions.

        Under the usual umask a default 0o666 would be readable by every user
        of a shared machine. POSIX only; tested on Linux."""
        repo = _init_repo(tmp_path / "repo")
        output = tmp_path / "r.html"

        result = _run_console_script(["generate", "--output", str(output)], cwd=repo)

        assert result.returncode == 0, result.stderr
        assert output.stat().st_mode & 0o777 == 0o600
        assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")], "no temporary left"

    @pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
    @pytest.mark.parametrize("mode", [0o644, 0o640, 0o600])
    def test_a_rewritten_report_keeps_the_mode_its_owner_gave_it(
        self, tmp_path: Path, mode: int
    ) -> None:
        repo = _init_repo(tmp_path / "repo")
        output = tmp_path / "r.html"
        output.write_text("old", encoding="utf-8")
        output.chmod(mode)

        result = _run_console_script(["generate", "--output", str(output)], cwd=repo)

        assert result.returncode == 0, result.stderr
        assert output.read_text(encoding="utf-8") != "old", "the report was written"
        assert output.stat().st_mode & 0o777 == mode

    def test_a_discovered_config_file_says_what_it_changed(self, tmp_path: Path) -> None:
        """Turning the ranking on from a file nobody asked for must not be silent."""
        repo = _init_repo(tmp_path / "repo")
        (repo / "reveille.toml").write_text(
            '[ranking]\nenabled = true\n[filters]\nexclude_authors = ["Bob"]\n',
            encoding="utf-8",
        )

        result = _run_console_script(["generate", "--output", str(tmp_path / "r.html")], cwd=repo)

        assert result.returncode == 0
        assert "ranking.enabled" in result.stderr
        assert "filters.exclude_authors" in result.stderr
        assert "It turns on the contributor ranking and leaves out 1 author." in result.stderr
        assert "Pass --no-config to ignore the file." in result.stderr

    def test_no_config_ignores_a_discovered_file(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        (repo / "reveille.toml").write_text("[ranking]\nenabled = true\n", encoding="utf-8")
        output = tmp_path / "r.json"

        result = _run_console_script(
            ["generate", "--no-config", "--format", "json", "--output", str(output)], cwd=repo
        )

        assert result.returncode == 0, result.stderr
        assert "Loaded settings" not in result.stderr
        assert '"enabled": false' in output.read_text(encoding="utf-8")

    def test_no_config_with_a_config_file_cannot_run(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        (repo / "reveille.toml").write_text("", encoding="utf-8")

        result = _run_console_script(
            ["generate", "--no-config", "--config", "reveille.toml"], cwd=repo
        )

        assert result.returncode == 2
        assert "not both" in result.stderr

    def test_init_refuses_a_symlinked_config_destination(self, tmp_path: Path) -> None:
        """A dangling link passes an `exists()` check and still redirects."""
        target = tmp_path / "not-yet-there.txt"
        link = tmp_path / "reveille.toml"
        link.symlink_to(target)

        with pytest.raises(OutputPathError, match="symbolic link"):
            write_init_config(link, force=False)

        assert not target.exists()

    def test_init_refuses_a_symlinked_mailmap(self, tmp_path: Path) -> None:
        """`.mailmap` is Git-native, so a repository can ship it as a link."""
        victim = tmp_path / "victim_rc"
        victim.write_text("USER DATA", encoding="utf-8")
        link = tmp_path / ".mailmap"
        link.symlink_to(victim)

        with pytest.raises(OutputPathError, match="symbolic link"):
            write_mailmap_template(link, force=True)

        assert victim.read_text(encoding="utf-8") == "USER DATA"

    @pytest.mark.parametrize("force", [False, True])
    def test_init_refusing_the_mailmap_writes_nothing(self, tmp_path: Path, force: bool) -> None:
        """Both destinations are checked before either is written, so a refusal leaves no half."""
        repo = tmp_path / "r"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        if force:
            (repo / "reveille.toml").write_text("# mine\n", encoding="utf-8")
        (repo / ".mailmap").symlink_to(tmp_path / "victim")

        args = ["init", "--mailmap", *(["--force"] if force else [])]
        result = _run_console_script(args, cwd=repo)

        assert result.returncode == 2, result.stderr
        assert "symbolic link" in result.stderr
        if force:
            assert (repo / "reveille.toml").read_text(encoding="utf-8") == "# mine\n"
        else:
            assert not (repo / "reveille.toml").exists()
        assert "written" not in result.stdout
        assert not (tmp_path / "victim").exists()

    @pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes are POSIX")
    @pytest.mark.parametrize("mailmap", ["pipe", "read-only"])
    def test_a_mailmap_that_cannot_be_replaced_writes_neither_file(
        self, tmp_path: Path, mailmap: str
    ) -> None:
        """Only a link was checked first: a pipe let `--force` replace the config, then exit 2."""
        repo = tmp_path / "r"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / "reveille.toml").write_text("# mine\n", encoding="utf-8")
        if mailmap == "pipe":
            os.mkfifo(repo / ".mailmap")
        else:
            (repo / ".mailmap").write_text("# theirs\n", encoding="utf-8")
            (repo / ".mailmap").chmod(0o444)

        result = _run_console_script(["init", "--mailmap", "--force"], cwd=repo)

        assert result.returncode == 2, result.stderr
        assert (repo / "reveille.toml").read_text(encoding="utf-8") == "# mine\n"
        assert "written" not in result.stdout

    def test_a_quoted_false_does_not_enable_the_ranking(self, tmp_path: Path) -> None:
        """`bool("false")` is True, and the wrong direction to fail in.

        A configuration that reads as "off" must never produce tiered named
        individuals -- least of all one auto-discovered from a clone.
        """
        with pytest.raises(ConfigurationError, match="true or false"):
            load_config_from_toml(_write_toml(tmp_path, '[ranking]\nenabled = "false"\n'))

    @pytest.mark.parametrize(
        ("body", "message"),
        [
            ('[filters]\nmin_commits = "abc"\n', "whole number"),
            ("[filters]\nexclude_authors = 5\n", "list of strings"),
            ('[filters]\nexclude_authors = "abc"\n', "list of strings"),
            ('[ranking]\nweights = "x"\n', "table of named weights"),
            # `str()` on a table or an array succeeds, so these produced a
            # title of "{'a': 1}" and an output path of "[1, 2]" -- written
            # out with exit 0 rather than refused.
            ("[report]\ntitle = { a = 1 }\n", "expected a string, got dict"),
            ("[report]\noutput = [1, 2]\n", "expected a string, got list"),
            ("[report]\nbranch = 7\n", "expected a string, got int"),
        ],
    )
    def test_malformed_config_raises_a_typed_error(
        self, body: str, message: str, tmp_path: Path
    ) -> None:
        """These were bare int()/list() calls that escaped as tracebacks.

        The CLI catches ConfigurationError only, so each printed a Rich
        traceback and exited 1 -- which on this project's published contract
        means "ran correctly, negative answer" rather than "could not run".
        """
        with pytest.raises(ConfigurationError, match=message):
            load_config_from_toml(_write_toml(tmp_path, body))


@pytest.mark.integration
class TestExclusionActuallyExcludes:
    """`--exclude-author` is the one operation whose purpose is privacy."""

    def test_excludes_a_person_renamed_by_a_mailmap(self, tmp_path: Path) -> None:
        """`git log --format=%an` shows the pre-mailmap name; users copy that.

        Matching only the resolved name left the person fully identified in
        the report, by name and address, with exit code 0 and no diagnostic.
        """
        repo = _init_repo(tmp_path / "repo", author="Bob Jones", email="bob@corp.example")
        (repo / ".mailmap").write_text(
            "Robert Jones <bob@corp.example> Bob Jones <bob@corp.example>\n",
            encoding="utf-8",
        )
        _run(["git", "add", "-A"], repo)
        _run(
            ["git", "commit", "-qm", "mailmap"],
            repo,
            {
                "GIT_AUTHOR_NAME": "Alice Smith",
                "GIT_AUTHOR_EMAIL": "alice@corp.example",
                "GIT_COMMITTER_NAME": "Alice Smith",
                "GIT_COMMITTER_EMAIL": "alice@corp.example",
            },
        )

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=["Bob Jones"]
        )
        names = {c.author_name for c in commits}

        assert not any("Jones" in n for n in names), f"still present: {names}"

    def test_an_exclusion_that_matches_nothing_is_reported(self, tmp_path: Path) -> None:
        """Silence makes a typo indistinguishable from a working filter.

        That matters most in the case the flag exists for: somebody asked to
        be left out, and the report was generated believing they had been.
        """
        repo = _init_repo(tmp_path / "repo")
        reader = GitReader(repo)
        reader.read_commits(
            branch="main", since=None, until=None, exclude_authors=["Nobody At All"]
        )

        assert reader.unmatched_exclusions == ("nobody at all",)

    def test_a_reused_reader_does_not_report_a_stale_failure(self, tmp_path: Path) -> None:
        """The attribute was assigned only when non-empty, so it never cleared.

        `GitReader` is a public class with a public attribute and no documented
        single-use constraint. A second call with a filter that matched -- or
        with no filter at all -- still reported the first call's failure, which
        is a warning about a filter the caller did not ask for.
        """
        repo = _init_repo(tmp_path / "repo")
        reader = GitReader(repo)

        reader.read_commits(
            branch="main", since=None, until=None, exclude_authors=["Nobody At All"]
        )
        assert reader.unmatched_exclusions == ("nobody at all",)

        reader.read_commits(branch="main", since=None, until=None, exclude_authors=[])
        assert reader.unmatched_exclusions == ()


@pytest.mark.integration
class TestExclusionCoversEveryAlias:
    """`--exclude-author` names a person, and a person can have aliases."""

    def test_excluding_any_alias_removes_the_person(self, tmp_path: Path) -> None:
        """Matching the literal value alone left the person in the report.

        With a `.mailmap` folding an old address onto a new one, excluding the
        old address dropped only the commit authored under it — the person
        remained under their canonical identity, exit 0, no diagnostic. For the
        one flag whose stated purpose is privacy, that is the wrong direction
        to be approximate in.
        """
        repo = _init_repo(tmp_path / "repo", author="Alice New", email="alice@new.test")
        (repo / ".mailmap").write_text(
            "Alice New <alice@new.test> <alice.old@old.test>\n", encoding="utf-8"
        )
        _run(["git", "add", "-A"], repo)
        _run(
            ["git", "commit", "-qm", "old identity"],
            repo,
            {
                "GIT_AUTHOR_NAME": "Alice Old",
                "GIT_AUTHOR_EMAIL": "alice.old@old.test",
                "GIT_COMMITTER_NAME": "Alice Old",
                "GIT_COMMITTER_EMAIL": "alice.old@old.test",
            },
        )

        # A second contributor, so excluding Alice leaves a report to inspect.
        # Without one, excluding her empties the window and the reader raises
        # EmptyRepositoryError -- correct behaviour, but it proves nothing
        # about which identities were matched.
        (repo / "b.txt").write_text("b\n", encoding="utf-8")
        _run(["git", "add", "-A"], repo)
        _run(
            ["git", "commit", "-qm", "bob"],
            repo,
            {
                "GIT_AUTHOR_NAME": "Bob",
                "GIT_AUTHOR_EMAIL": "bob@example.com",
                "GIT_COMMITTER_NAME": "Bob",
                "GIT_COMMITTER_EMAIL": "bob@example.com",
            },
        )

        for value in ("alice.old@old.test", "alice@new.test", "Alice New"):
            commits = GitReader(repo).read_commits(
                branch="main", since=None, until=None, exclude_authors=[value]
            )
            remaining = {c.author_email.lower() for c in commits}

            assert "alice@new.test" not in remaining, f"{value!r} left the person present"
            assert remaining == {"bob@example.com"}, f"{value!r} removed the wrong people"


@pytest.mark.integration
class TestIdentityFieldsAreBounded:
    """Git imposes no length limit; the threat model requires one."""

    def test_a_vast_author_name_does_not_inflate_the_report(self, tmp_path: Path) -> None:
        """One field turned a four-commit repository into a 6.5 MB report.

        The name is repeated in the contributor table, two bar charts, every
        tooltip, the heatmap contributor list, and the JSON and CSV, so its
        cost is multiplied several times over. A 1,000,000-character name
        reached 1.5 GB of resident memory before this cap.
        """
        repo = _init_repo(tmp_path / "repo")
        # Written as an object: Windows caps the environment at 32,767 characters.
        tree = _run(["git", "rev-parse", "HEAD^{tree}"], repo).strip()
        parent = _run(["git", "rev-parse", "HEAD"], repo).strip()
        who = f"{'A' * 100_000} <long@example.com> 1700000000 +0000"
        body = f"tree {tree}\nparent {parent}\nauthor {who}\ncommitter {who}\n\nlong\n"
        sha = subprocess.run(
            ["git", "hash-object", "-t", "commit", "-w", "--stdin"],
            cwd=repo,
            input=body.encode(),
            capture_output=True,
            check=True,
        ).stdout.decode()
        _run(["git", "update-ref", "refs/heads/main", sha.strip()], repo)

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )
        longest = max(len(c.author_name) for c in commits)

        assert longest <= 257, f"author name not bounded: {longest} characters"

    def test_a_vast_address_is_bounded_too(self, tmp_path: Path) -> None:
        """RFC 5321 caps an address at 320 characters; git does not enforce it."""
        repo = _init_repo(tmp_path / "repo")
        _run(
            ["git", "commit", "-qm", "long", "--allow-empty"],
            repo,
            {
                "GIT_AUTHOR_NAME": "Long",
                "GIT_AUTHOR_EMAIL": "b" * 50_000 + "@example.com",
                "GIT_COMMITTER_NAME": "Long",
                "GIT_COMMITTER_EMAIL": "b" * 50_000 + "@example.com",
            },
        )

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )
        longest = max(len(c.author_email) for c in commits)

        assert longest <= 321, f"address not bounded: {longest} characters"

    def test_an_ordinary_name_is_untouched(self, tmp_path: Path) -> None:
        """The cap must not disturb real data."""
        repo = _init_repo(tmp_path / "repo", author="Ada Lovelace", email="ada@example.com")

        commits = GitReader(repo).read_commits(
            branch="main", since=None, until=None, exclude_authors=[]
        )

        assert commits[0].author_name == "Ada Lovelace"
        assert commits[0].author_email == "ada@example.com"


def _is_transient_git_lock(relative: str) -> bool:
    """True for a git lock file, which is machinery rather than content.

    `.git/index.lock`, `.git/objects/maintenance.lock`, `.git/config.lock` and
    the per-ref `*.lock` files exist only while some git process holds them. A
    lock is none of the four things the guarantee names -- contents, history,
    index or refs -- and whether one is present at snapshot time is a function
    of timing, not of what analysis did.

    Git spawns `git maintenance run --auto` in the background after commands
    such as `commit`, so a lock created by the fixture's own setup can vanish
    between the two snapshots. That is exactly what happened: one CI worker
    reported "analysis removed files: ['.git/objects/maintenance.lock']" for a
    file analysis never touched. The fixtures now disable that maintenance,
    which removes the cause; this removes the guard's sensitivity to it, so a
    future environment that reintroduces background housekeeping does not make
    the suite flaky again.

    A lock still *present after* analysis is a different matter and a real
    defect -- a stale `.git/index.lock` blocks every subsequent git command in
    the user's repository -- so it is asserted separately rather than excluded
    silently.

    Args:
        relative: A repository-relative POSIX path.

    Returns:
        Whether the path is one of git's own lock files.
    """
    return relative.startswith(".git/") and relative.endswith(".lock")


def _git_locks(root: Path) -> list[str]:
    """Return any git lock files currently present under `root`."""
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*.lock")
        if path.is_file() and _is_transient_git_lock(path.relative_to(root).as_posix())
    )


def _content_manifest(root: Path) -> dict[str, str]:
    """The repository's content: every file except git's transient locks.

    Args:
        root: Repository root to walk.

    Returns:
        Relative POSIX path to hex digest, locks excluded.
    """
    return {
        path: digest
        for path, digest in _repository_manifest(root).items()
        if not _is_transient_git_lock(path)
    }


def _repository_manifest(root: Path) -> dict[str, str]:
    """Map every file under `root`, including `.git`, to its SHA-256.

    Args:
        root: Repository root to walk.

    Returns:
        Relative POSIX path to hex digest. Symlinks are skipped: their
        target's bytes are not the link's identity, and following them
        could walk outside the repository.
    """
    manifest: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        manifest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return manifest


class TestAnalysisNeverModifiesTheRepository:
    """`reveille capabilities` publishes this, so it is asserted here.

    The claim, verbatim: "Analysis never changes the repository's Git data:
    its history, refs, index, objects or configuration." The narrower wording
    is deliberate: a reveille.toml naming `.git/HEAD` is refused, but the
    claim does not cover the working tree. The refusal beside it is stronger:
    Reveille will not "alter the contents, history, index or refs
    of a repository".

    Asserted at runtime, over the whole repository including `.git`,
    because the static guard in `tests/unit/test_architecture.py` can only
    see the dispatch shapes it knows. Measured: of seven ways to write
    through GitPython, that guard saw two. `repo.config_writer()`,
    `repo.index.commit()`, `repo.create_tag()`, an aliased
    `g = repo.git; g.gc()` and `getattr(repo.git, "gc")()` all passed it.
    A hash of every byte before and after does not care how the write was
    dispatched.

    What this cannot do is cover a path the test never exercises, which is
    why the static guard stays. Two guards, neither sufficient alone.
    """

    _COMMANDS = (
        ["summary", "--format", "json"],
        ["summary", "--exclude-path", "zz", "--exclude-author", "x@e.test"],
        ["brief", "--since", "2000-01-01", "--format", "json"],
        ["who-changed", "a.txt"],
        ["changed-with", "a.txt"],
        ["validate"],
        ["state", "--format", "json"],
        ["repos"],
    )
    # `generate` and `init` write a file, so the empty-directory check cannot hold
    # (`generate` has the next test); the rest open no repository.
    _ELSEWHERE = frozenset({"generate", "init", "capabilities", "skill", "help"})

    def test_every_other_command_is_listed(self) -> None:
        """A new command fails here until it is added to `_COMMANDS`."""
        listed = {command[0] for command in self._COMMANDS}
        assert listed == set(typer.main.get_command(app).commands) - self._ELSEWHERE

    @pytest.mark.parametrize("command", _COMMANDS, ids=lambda c: "-".join(c[:2]))
    def test_no_other_command_writes_into_the_repository_or_where_it_runs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: list[str]
    ) -> None:
        """Every byte of the repository, `.git` included, is unchanged, and the
        directory the command runs in stays empty: these commands write stdout only."""
        repo = _init_repo(tmp_path / "victim")
        # A changed time with unchanged content: a status that may write refreshes the index.
        os.utime(repo / "a.txt", (1_800_000_000, 1_800_000_000))
        here = tmp_path / "here"
        here.mkdir()
        monkeypatch.chdir(here)
        before = _content_manifest(repo)
        assert before, "the manifest is empty; it would pass whatever happened"
        target = [str(tmp_path)] if command[0] == "repos" else ["--repo", str(repo)]

        result = CliRunner().invoke(app, [*command, *target])

        assert result.exit_code == ExitCode.SUCCESS, result.stderr
        assert _content_manifest(repo) == before
        assert list((repo / ".git").rglob("*.lock")) == [], "a lock was left behind"
        assert list(here.iterdir()) == []

    @pytest.mark.parametrize(
        ("output_format", "ranking", "deterministic"),
        [
            ("html", False, False),
            ("html", True, False),
            ("html", False, True),
            ("json", False, False),
            ("csv", False, False),
        ],
    )
    def test_analysis_leaves_the_repository_byte_identical(
        self,
        tmp_path: Path,
        output_format: str,
        ranking: bool,
        deterministic: bool,
    ) -> None:
        """With the output written outside it, nothing in the repository moves."""
        repo = _init_repo(tmp_path / "victim")
        before = _content_manifest(repo)
        assert before, "the manifest is empty; it would pass whatever happened"

        generate_report(
            ReportConfig(
                repo_path=repo,
                output_path=tmp_path / f"out.{output_format}",
                output_format=output_format,
                ranking_enabled=ranking,
                deterministic=deterministic,
            )
        )

        assert _git_locks(repo) == [], "analysis left a git lock behind"
        after = _content_manifest(repo)
        changed = sorted(
            path for path in before.keys() & after.keys() if before[path] != after[path]
        )
        assert changed == [], f"analysis modified tracked or git files: {changed}"
        assert sorted(before.keys() - after.keys()) == [], "analysis removed files"
        assert sorted(after.keys() - before.keys()) == [], "analysis added files"

    def test_the_only_new_path_is_the_report_you_asked_for(self, tmp_path: Path) -> None:
        """Writing the report into the repository is the documented exception.

        The default output path is the working directory, which is usually
        the repository being read. That is the one write analysis makes, it
        is the file the caller named, and nothing else may change.
        """
        repo = _init_repo(tmp_path / "victim")
        before = _content_manifest(repo)

        generate_report(
            ReportConfig(
                repo_path=repo,
                output_path=repo / "reveille-report.html",
                output_format="html",
            )
        )

        assert _git_locks(repo) == [], "analysis left a git lock behind"
        after = _content_manifest(repo)
        assert sorted(after.keys() - before.keys()) == ["reveille-report.html"]
        changed = sorted(
            path for path in before.keys() & after.keys() if before[path] != after[path]
        )
        assert changed == [], f"analysis also modified: {changed}"

    def test_the_manifest_notices_a_change(self, tmp_path: Path) -> None:
        """Positive control. Without it the assertions above prove nothing.

        A manifest that silently returned the same value for a changed
        file, or skipped `.git` entirely, would pass every test in this
        class. So write into `.git/config` -- the exact thing
        `repo.config_writer()` does -- and require the manifest to see it.
        """
        repo = _init_repo(tmp_path / "victim")
        before = _repository_manifest(repo)

        config = repo / ".git" / "config"
        config.write_text(config.read_text() + "\n[reveille]\n\tprobe = true\n")

        after = _repository_manifest(repo)
        assert ".git/config" in before, "the manifest does not cover .git"
        assert before[".git/config"] != after[".git/config"], (
            "the manifest did not notice a write into .git/config"
        )


class TestTheManifestIsNotFooledByGitHousekeeping:
    """The race that made the guard above flaky, reproduced deterministically.

    `test_analysis_leaves_the_repository_byte_identical[csv-False-False]` failed
    on one CI worker with "analysis removed files:
    ['.git/objects/maintenance.lock']". Analysis had not removed anything: git
    had spawned `git maintenance run --auto` in the background after the
    fixture's own commit, the lock existed when the first snapshot was taken,
    and the background process had finished and removed it by the second.

    The fixtures now set `maintenance.auto=false` and `gc.auto=0`, which removes
    the cause. These tests remove the guard's sensitivity to it, so the suite
    does not become flaky again if some future environment reintroduces
    background housekeeping.
    """

    def test_a_lock_that_comes_and_goes_does_not_look_like_a_change(
        self,
        tmp_path: Path,
    ) -> None:
        """The exact shape of the CI failure, without the timing."""
        repo = _init_repo(tmp_path / "victim")
        lock = repo / ".git" / "objects" / "maintenance.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("", encoding="utf-8")

        before = _content_manifest(repo)
        raw_before = _repository_manifest(repo)

        lock.unlink()  # the background maintenance finishes

        after = _content_manifest(repo)
        raw_after = _repository_manifest(repo)

        assert before == after, "a transient git lock still perturbs the content manifest"
        assert raw_before != raw_after, (
            "the unfiltered manifest no longer sees the lock, so this test is "
            "not exercising the exclusion it exists to check"
        )

    def test_a_lock_left_behind_is_still_reported(self, tmp_path: Path) -> None:
        """Excluding locks from the comparison must not hide a stale one.

        A stale `.git/index.lock` blocks every subsequent git command in the
        user's repository. That is a real defect, so it is asserted on its own
        rather than swallowed by the exclusion.
        """
        repo = _init_repo(tmp_path / "victim")
        assert _git_locks(repo) == []

        stale = repo / ".git" / "index.lock"
        stale.write_text("", encoding="utf-8")

        assert _git_locks(repo) == [".git/index.lock"]

    def test_a_lock_outside_git_is_not_treated_as_housekeeping(
        self,
        tmp_path: Path,
    ) -> None:
        """`poetry.lock` is content. The exclusion is scoped to `.git/`."""
        repo = _init_repo(tmp_path / "victim")
        (repo / "poetry.lock").write_text("x\n", encoding="utf-8")

        assert _git_locks(repo) == []
        assert "poetry.lock" in _content_manifest(repo)
        assert not _is_transient_git_lock("poetry.lock")


def _commit_as(repo: Path, name: str, email: str) -> None:
    _run(
        ["git", "commit", "-qm", "c", "--allow-empty"],
        repo,
        {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": "2024-03-02T10:00:00+00:00",
            "GIT_COMMITTER_DATE": "2024-03-02T10:00:00+00:00",
        },
    )


def _identities(repo: Path, exclude: list[str] | None = None) -> set[tuple[str, str]]:
    commits = GitReader(repo).read_commits(
        branch="main", since=None, until=None, exclude_authors=exclude or []
    )
    return {(c.author_name, c.author_email) for c in commits}


@pytest.mark.integration
class TestNamesCannotHideTheirOwnText:
    """A name must display as the characters it contains, in their order.

    A right-to-left override made "\\u202eevil\\u202c Name" display as
    "live Name" in the contributor table and the chart legend, and a
    zero-width space let two names that look identical be different
    contributors. Direction overrides and isolates, the zero-width space and
    the byte-order mark are removed from names. The joiners and direction
    marks that real Arabic, Hebrew, Persian and Indic names use are kept, and
    addresses are left alone: an address is the identity key (ADR 0002), so
    changing one could merge two people.
    """

    def test_a_direction_override_is_removed(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        _commit_as(repo, "‮evil‬ Name", "s@example.com")

        assert ("evil Name", "s@example.com") in _identities(repo)

    def test_isolates_zero_width_space_and_bom_are_removed(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        _commit_as(repo, "⁧Zero​Width﻿⁩", "z@example.com")

        assert ("ZeroWidth", "z@example.com") in _identities(repo)

    def test_characters_real_names_need_are_kept(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        persian = "می‌رزا"  # ZWNJ
        devanagari = "क्‍ष"  # ZWJ
        hebrew = "דוד ‏(2)"  # RLM
        for index, name in enumerate((persian, devanagari, hebrew)):
            _commit_as(repo, name, f"n{index}@example.com")

        names = {name for name, _ in _identities(repo)}

        assert {persian, devanagari, hebrew} <= names

    def test_an_address_is_not_changed(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        _commit_as(repo, "Plain", "a​b@example.com")

        assert ("Plain", "a​b@example.com") in _identities(repo)

    def test_a_mapped_name_is_cleaned_too(self, tmp_path: Path) -> None:
        repo = _init_repo(tmp_path / "repo")
        (repo / ".mailmap").write_text("‮evil‬ Name <real@example.com>\n", encoding="utf-8")

        assert _contributor_names(repo, tmp_path) == ["evil Name"]

    @pytest.mark.parametrize("given", ["‮evil‬ Name", "evil Name"])
    def test_either_spelling_excludes_the_author(self, tmp_path: Path, given: str) -> None:
        """The raw name is what `git log` shows; the clean one is what the report shows."""
        repo = _init_repo(tmp_path / "repo")
        _commit_as(repo, "‮evil‬ Name", "s@example.com")

        addresses = {email for _, email in _identities(repo, exclude=[given])}

        assert "s@example.com" not in addresses
        assert "real@example.com" in addresses, "positive control: only one author left"


@pytest.mark.integration
def test_a_name_of_invisible_characters_only_shows_the_address(tmp_path: Path) -> None:
    """Stripped, it was an empty cell in the table and an empty legend entry."""
    repo = _init_repo(tmp_path / "repo")
    _commit_as(repo, "‮​﻿", "ghost@example.com")

    assert ("ghost@example.com", "ghost@example.com") in _identities(repo)
