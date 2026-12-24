# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Application service for report generation.

Reads commits, aggregates and optionally ranks contributors, and renders HTML,
JSON or CSV. Imports no GitPython, Jinja2, Plotly or Typer; progress goes to a
`ProgressEvent` callback the CLI displays.
"""

from __future__ import annotations

import contextlib
import datetime
import logging
import os
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from reveille import __version__
from reveille.adapters.git_reader import (
    GitReader,
    find_repositories,
    is_repository,
    main_worktree_of,
    resume_git,
    stop_running_git,
)
from reveille.adapters.renderer import Renderer
from reveille.config import ReportConfig
from reveille.domain.areas import who_changed
from reveille.domain.brief import describe_range
from reveille.domain.coauthors import co_authors_only
from reveille.domain.cochange import changed_with
from reveille.domain.models import (
    SCHEMA_VERSION,
    AnalysisProvenance,
    Commit,
    ProgressEvent,
    RankedContributor,
    ReportData,
)
from reveille.domain.pseudonyms import hide_emails
from reveille.domain.ranking import RANKING_LIMITS, rank_contributors
from reveille.domain.repositories import (
    MAX_SEARCH_DEPTH,
    RepositoryActivity,
    describe_repository,
)
from reveille.exceptions import (
    EmptyRepositoryError,
    NoRepositoryReadError,
    RepositoryError,
    ReveilleError,
)
from reveille.undecoded import shell_word

_logger = logging.getLogger(__name__)


def generate_report(
    config: ReportConfig,
    on_progress: Callable[[ProgressEvent], None] | None = None,
    on_notice: Callable[[str], None] | None = None,
) -> list[Path]:
    """Generate the report and write it to the configured output path.

    Args:
        config: Validated report configuration.
        on_progress: Called with a ProgressEvent at each stage boundary.
        on_notice: Called with one sentence per caveat about how the report was produced.

    Returns:
        The absolute paths written.

    Raises:
        RepositoryError: If the target path is not a readable Git repository.
        EmptyRepositoryError: If no commits exist within the analysis window.
        OutputPathError: If the output file cannot be written.
        RenderError: If the HTML template fails to render.
    """
    report_data = build_report_data(config, on_progress, on_notice)
    _note_cut_csv(config, report_data, on_notice)
    _note_ranking_limits(config, on_notice)
    renderer = Renderer()
    paths: list[Path] = []
    if config.output_format == "html":
        paths.append(renderer.render(report_data, config.output_path))
    if config.output_format == "json":
        paths.append(renderer.render_json(report_data, config.output_path.with_suffix(".json")))
    if config.output_format == "csv":
        paths.append(renderer.render_csv(report_data, config.output_path.with_suffix(".csv")))
    _logger.debug("wrote %d output file(s): %s", len(paths), [str(p) for p in paths])
    return paths


def report_text(
    config: ReportConfig,
    on_progress: Callable[[ProgressEvent], None] | None = None,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    """Return the report as text in the configured format, for `--output -` (ADR 0015).

    Arguments as for `generate_report`; the output path is unused.
    """
    report_data = build_report_data(config, on_progress, on_notice)
    _note_cut_csv(config, report_data, on_notice)
    _note_ranking_limits(config, on_notice)
    renderer = Renderer()
    if config.output_format == "json":
        return renderer.json_text(report_data)
    if config.output_format == "csv":
        return renderer.csv_text(report_data)
    return renderer.html_text(report_data)


def summary_text(
    config: ReportConfig,
    output_format: str,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    """Summarise the repository, naming nobody, as "json", "markdown" or "text" (ADR 0015).

    Reads no line counts, so it costs a fraction of a full report. Output
    settings in `config` are unused; `on_notice` is as for `generate_report`.
    """
    data = build_report_data(config, on_notice=on_notice, line_counts=False)
    return Renderer().summary_text(data, output_format)


def who_changed_text(
    config: ReportConfig,
    path: str,
    output_format: str,
    limit: int,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    """State who changed one path in the window (ADR 0015).

    Reads only commits touching the path, without line counts.

    Args:
        config: Validated configuration; output settings are unused.
        path: A repository-relative path, file or directory.
        output_format: "json" or "text".
        limit: The most names any list carries.
        on_notice: As for generate_report.

    Raises:
        EmptyRepositoryError: If no commit in the window changed the path.
    """
    _reader, tip, commits, window = _commits_changing(config, path, on_notice)
    return Renderer.who_changed_text(
        who_changed(path, commits), window, output_format, limit, analysed_commit=tip
    )


def changed_with_text(
    config: ReportConfig,
    path: str,
    output_format: str,
    limit: int,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    """State which files changed in the commits that changed one path (ADR 0034).

    Names no one. Reads the commits touching the path, then the names of every
    file each of them changed.

    Args:
        config: Validated configuration; output settings are unused.
        path: A repository-relative file or directory, not the root.
        output_format: "json" or "text".
        limit: The most files the list carries.
        on_notice: As for generate_report.

    Raises:
        EmptyRepositoryError: If no commit in the window changed the path.
    """
    reader, tip, commits, window = _commits_changing(
        config, path, on_notice, command="changed-with"
    )
    history = reader.changed_files([c.sha for c in commits], config.exclude_paths)
    return Renderer.changed_with_text(
        changed_with(path, history), window, output_format, limit, analysed_commit=tip
    )


def _commits_changing(
    config: ReportConfig,
    path: str,
    on_notice: Callable[[str], None] | None,
    command: str = "who-changed",
) -> tuple[GitReader, str | None, list[Commit], tuple[datetime.date, datetime.date]]:
    """Read the commits in the window that changed `path`, with what to say about them.

    Args:
        config: Validated configuration.
        path: A repository-relative path, file or directory.
        on_notice: As for generate_report.
        command: The command asked, named in the hint for a nested repository.

    Returns:
        The reader, the analysed commit, the commits newest first, and the window.

    Raises:
        EmptyRepositoryError: If no commit in the window changed the path, with why.
    """
    reader = GitReader(config.repo_path)
    tip = reader.resolve_head_sha(config.branch)
    cutoff = _today() if config.until is None and not config.deterministic else None
    try:
        commits = _read_noting_shallow(
            reader,
            on_notice,
            branch=config.branch,
            since=config.since,
            until=config.until,
            exclude_authors=config.exclude_authors,
            exclude_paths=config.exclude_paths,
            exclude_commits=config.exclude_commits,
            dated_until=cutoff,
            line_counts=False,
            path=path,
        )
    except EmptyRepositoryError as exc:
        if tip is None and config.branch is None:
            raise EmptyRepositoryError(reader.no_commits_reason()) from exc
        _refuse_a_path_in_another_repository(config.repo_path, path, command)
        _refuse_a_path_in_a_submodule_not_here(reader, path, tip)
        said = f"No commit in the analysis window changed '{path}'"
        raise EmptyRepositoryError(
            f"{said}{_why_no_commit_changed(reader, config, path, tip, cutoff)}."
        ) from exc
    if reader.commits_dated_after and cutoff is not None:
        _notify(
            on_notice,
            f"{_count(reader.commits_dated_after)} dated after {cutoff.isoformat()} and not counted.",
        )
    if reader.is_shallow():
        _notify(on_notice, _SHALLOW_NOTE)
    # Git reads a path's history without following a rename; say where the rest is.
    if (old := reader.renamed_into(commits[-1].sha, path)) is not None:
        _notify(
            on_notice,
            f"'{path}' was renamed from '{old}' in {commits[-1].sha[:12]}; its commits before "
            f"that are counted under the old path: reveille {command} {shell_word(old)}",
        )
    first = min(c.timestamp.date() for c in commits)
    window_end = cutoff if cutoff is not None else _resolve_window_end(config, commits)
    return reader, tip, commits, (max(config.since, first) if config.since else first, window_end)


def _why_no_commit_changed(
    reader: GitReader,
    config: ReportConfig,
    path: str,
    tip: str | None,
    cutoff: datetime.date | None,
) -> str:
    """Say why no commit in the window changed `path`, as a clause, or nothing.

    Each reason is a count from this path's own history, not the whole branch's:
    commits dated after `cutoff`, as the empty read counted them, and whether the
    same read finds any once the author exclusions are dropped.

    Args:
        reader: The reader whose path-limited read found nothing.
        config: The configuration read with.
        path: The repository-relative path asked about.
        tip: The commit the history was read from, or None.
        cutoff: The end of a default window, or None.

    Returns:
        A clause starting with ", " or "; ", or "" when nothing can be said.
    """
    reasons = []
    dated = reader.commits_dated_after
    if dated and cutoff is not None:
        some, them = ("1 commit", "it") if dated == 1 else (f"{dated:,} commits", "them")
        reasons.append(
            f"{some} dated after {cutoff.isoformat()} did; --until with a later date counts {them}"
        )
    if config.exclude_authors:
        try:
            excluded = GitReader(config.repo_path).read_commits(
                branch=config.branch,
                since=config.since,
                until=config.until,
                exclude_authors=[],
                dated_until=cutoff,
                line_counts=False,
                path=path,
                exclude_paths=config.exclude_paths,
                exclude_commits=config.exclude_commits,
                report_unmatched=False,
                co_authors=False,
            )
        except EmptyRepositoryError:
            excluded = []
        if excluded:
            # Not counted: with one author excluded, a count would report that person's work.
            reasons.append("commits by an excluded author did")
    if reasons:
        return "; " + "; ".join(reasons)
    # Not on disk is a typo only if no commit ever had it: a sparse checkout leaves
    # files out, and a deleted file is gone.
    working_tree = os.path.lexists(config.repo_path / ".git")
    if working_tree and not os.path.lexists(config.repo_path / path) and tip is not None:
        ever = reader.ever_changed(path, tip)
        if ever is False:
            return ", and nothing by that name is in the working tree: check the path"
        if ever:
            return "; commits outside the window or the filters did"
    return ""


def state_text(repo_path: Path, output_format: str, limit: int) -> str:
    """Say where the repository at `repo_path` stands now, changing nothing (ADR 0024).

    Args:
        repo_path: The repository root.
        output_format: "json", "text", "markdown" or "line".
        limit: The most paths any list carries.
    """
    reader = GitReader(repo_path)
    state = reader.read_state()
    replace_refs, graft_file = reader.history_not_followed()
    return Renderer.state_text(
        state,
        name=repo_path.name,
        history_replaced=bool(replace_refs or graft_file),
        output_format=output_format,
        limit=limit,
    )


def _read_rows(
    found: list[Path],
    directory: Path,
    start: datetime.date,
    end: datetime.date,
    days: int,
    exclude_authors: list[str],
    until: datetime.date | None,
) -> tuple[list[RepositoryActivity], set[str]]:
    """Read each repository's row, and the --exclude-author values matched.

    `until` is as given, for `_repository_row`.
    """
    rows: list[RepositoryActivity] = []
    matched: set[str] = set()
    # Read in parallel, as a row mostly waits for Git. Each has its own reader and
    # Git runner; rows and their warnings keep the order the repositories were found in.
    held = _HeldWarnings()

    def read_row(path: Path) -> tuple[RepositoryActivity, set[str], list[logging.LogRecord]]:
        relative = path.relative_to(directory).as_posix()
        with held.on_this_thread() as records:
            row, matched_here = _repository_row(
                path, relative, start, end, days, exclude_authors, until
            )
        for record in records:
            # Printed before the rows, so each says which repository it is about; one
            # said once a run is about Git's configuration and keeps its words.
            if not getattr(record, "once", False):
                record.msg, record.args = f"{relative}: {record.getMessage()}", None
        return _as_shared(row, path, directory), matched_here, records

    try:
        with held.installed(), ThreadPoolExecutor(max_workers=_repository_workers()) as pool:
            try:
                for row, matched_here, records in pool.map(read_row, found):
                    rows.append(row)
                    matched |= matched_here
                    for record in records:
                        logging.getLogger(record.name).handle(record)
            except BaseException:
                # On a signal or Ctrl-C the pool waits for its workers, so stop their Git
                # first, or each read under way would run to its end.
                stop_running_git()
                raise
    finally:
        resume_git()  # the workers are done; a caller that goes on may run Git again
    return rows, matched


def repositories_text(
    directory: Path,
    *,
    depth: int,
    days: int,
    until: datetime.date | None,
    exclude_authors: list[str],
    output_format: str,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    """Give one row per repository under a directory, naming no one (ADR 0026).

    Args:
        directory: Where to search.
        depth: How many levels below it to search.
        days: The activity window's length, ending on `until`.
        until: The window's last day; today (UTC) if None.
        exclude_authors: Applied in every repository, as `summary` applies them.
        output_format: "text", "json", "markdown" or "csv".
        on_notice: As for generate_report.

    Raises:
        EmptyRepositoryError: If no repository is found.
        NoRepositoryReadError: If repositories were found and none could be read.
    """
    end = until if until is not None else _today()
    try:
        start = end - datetime.timedelta(days=days - 1)
    except OverflowError:
        start = datetime.date.min  # a window reaching past the calendar's first day
    found, unreadable = find_repositories(directory, depth)
    if not found and unreadable:
        # A directory not listed may hold one, so "none found" is not an answer.
        raise RepositoryError(
            f"No Git repository found in '{directory}' within {depth} "
            f"{'level' if depth == 1 else 'levels'}, but "
            f"{'1 directory' if len(unreadable) == 1 else f'{len(unreadable):,} directories'} "
            "could not be listed, and may hold one. "
            "Make it readable, or search a directory that is."
        )
    if unreadable:
        _notify(
            on_notice,
            "1 directory could not be listed and was not searched."
            if len(unreadable) == 1
            else f"{len(unreadable):,} directories could not be listed and were not searched.",
        )
    if not found:
        # `repos` searches below the directory, so a repository given is not a row.
        hint = (
            " It is a repository itself: give the directory that holds it, or run "
            "`reveille state` on it."
            if is_repository(directory)
            else " A larger --depth searches deeper."
            if depth < MAX_SEARCH_DEPTH
            else " Search a directory nearer the repositories."
        )
        raise EmptyRepositoryError(
            f"No Git repository found in '{directory}' within {depth} "
            f"{'level' if depth == 1 else 'levels'}.{hint}"
        )
    rows, matched = _read_rows(found, directory, start, end, days, exclude_authors, until)
    unmatched = [value for value in exclude_authors if value not in matched]
    if unmatched:
        _notify(
            on_notice,
            f"--exclude-author matched no commits in any repository for: {', '.join(unmatched)}",
        )
    answer = Renderer.repositories_text(
        rows, directory.name, (start, end), days, depth, output_format
    )
    # Every input failing is "could not run", not an answer (ADR 0028); the rows
    # still go out, because each says why.
    if all(row.status == "not_read" for row in rows):
        raise NoRepositoryReadError(
            "The 1 repository found could not be read; its row says why."
            if len(rows) == 1
            else f"None of the {len(rows):,} repositories found could be read; each row says why.",
            answer,
        )
    return answer


class _HeldWarnings(logging.Filter):
    """Holds back what a thread logs, so it can be given out later, in order.

    Each is given out in the order the repositories were found, named by the
    caller with the repository it is about.
    """

    def __init__(self) -> None:
        """Hold nothing until a thread asks."""
        super().__init__()
        self._local = threading.local()

    @contextlib.contextmanager
    def installed(self) -> Iterator[None]:
        """Filter every handler a `reveille` record reaches, until the block ends."""
        handlers: list[logging.Handler] = []
        logger: logging.Logger | None = logging.getLogger("reveille")
        while logger is not None:
            handlers.extend(logger.handlers)
            logger = logger.parent if logger.propagate else None
        for handler in handlers:
            handler.addFilter(self)
        try:
            yield
        finally:
            for handler in handlers:
                handler.removeFilter(self)

    @contextlib.contextmanager
    def on_this_thread(self) -> Iterator[list[logging.LogRecord]]:
        """Hold what this thread logs in the block; yield the records, in order."""
        records: list[logging.LogRecord] = []
        self._local.records = records
        try:
            yield records
        finally:
            self._local.records = None

    def filter(self, record: logging.LogRecord) -> bool:
        """Hold the record (False) if its thread asked; otherwise pass it on (True)."""
        records: list[logging.LogRecord] | None = getattr(self._local, "records", None)
        if records is None:
            return True
        if not records or records[-1] is not record:  # each handler sees it in turn; hold it once
            records.append(record)
        return False


def _repository_workers() -> int:
    """Return how many repositories `repos` reads at once: one per CPU, at most 4.

    Each read in flight holds its own history in memory, and 8 or 16 measured
    slower than 4 (commit a9ead3b).
    """
    return max(1, min(4, _usable_cpus() or 1))


def _usable_cpus() -> int | None:
    """Return how many CPUs this process may run on (its affinity mask), or None if unknown.

    A container or CI job pinned to one CPU still sees every CPU in
    `os.cpu_count()`. Python 3.13 reads the mask as `os.process_cpu_count()`.
    """
    counted = getattr(os, "process_cpu_count", None)
    if counted is not None:
        return cast("int | None", counted())
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count()


def _repository_row(
    path: Path,
    relative: str,
    start: datetime.date,
    end: datetime.date,
    days: int,
    exclude_authors: list[str],
    until: datetime.date | None,
) -> tuple[RepositoryActivity, set[str]]:
    """Read the row of repository `path` (`relative` to the directory searched), or say why not.

    A repository that has commits, none of them counted, is `empty` with the
    reason; one whose commits could not be read is `not_read`, as `summary`
    exits 2 there.

    Args:
        path: The repository.
        relative: Its path as shown.
        start: The window's first day.
        end: The window's last day.
        days: The window's length.
        exclude_authors: As given.
        until: `--until` as given, or None for a window ending today.

    Returns:
        The row, and the exclusion values that matched something in it.
    """
    try:
        reader = GitReader(path)
        branch = reader.read_metadata(0, 0, start, end).analysed_branch
        in_window = _read_or_empty(reader, start, end, exclude_authors)
        last_commit: datetime.date | None
        if in_window:
            last_commit = max(c.timestamp.date() for c in in_window)
        elif exclude_authors:
            # Which earlier commit is the last one counted turns on who made it.
            history = _read_or_empty(reader, None, end, exclude_authors)
            last_commit = max((c.timestamp.date() for c in history), default=None)
        else:
            # Only a date is needed from the history before the window.
            last_commit = reader.last_commit_date(end)
        row = describe_repository(
            relative,
            None if branch == "HEAD" else branch,
            last_commit,
            in_window,
            end,
            days,
            shallow=reader.is_shallow(),
        )
        matched = set(reader.matched_exclusions)
        if last_commit is None:
            row = replace(row, reason=_why_none_counted(reader, exclude_authors, end, until))
        return row, matched
    except ReveilleError as exc:
        # The first sentence, with the repository's own path made relative.
        reason = str(exc).replace(str(path), relative).split(". ")[0].rstrip(".")
        return RepositoryActivity(relative, "not_read", reason=reason), set()


def _refuse_a_path_in_another_repository(repo_path: Path, path: str, command: str) -> None:
    """Exit 2, not "no commit changed it", for a path inside a submodule or nested clone.

    That history is not this one's, so "no" would be a false negative. Asked only
    once no commit was found: a path changed here before it moved into another
    repository is answered from this history.

    Raises:
        RepositoryError: If a directory on the path is another repository.
    """
    parts = path.split("/")
    this_main = main_worktree_of(repo_path) or repo_path.resolve()
    for depth in range(1, len(parts) + 1):
        nested = "/".join(parts[:depth])
        where = f"'{path}' is" if depth == len(parts) else f"'{path}' is inside '{nested}',"
        if parts[depth - 1].casefold() == ".git":
            raise RepositoryError(
                f"{where} Git's own directory, whose files no commit records. Give a path "
                "in the working tree."
            )
        candidate = repo_path / nested
        if os.path.normpath(nested) == "." or not is_repository(candidate):
            continue
        rest = shell_word("/".join(parts[depth:]) or ".")
        ask = f"Ask it: `reveille {command} {rest} --repo {shell_word(str(candidate))}`."
        if main_worktree_of(candidate) == this_main:
            raise RepositoryError(
                f"{where} another working tree of this repository, with a checkout of its own. "
                f"{ask}"
            )
        raise RepositoryError(
            f"{where} another repository (a submodule or a nested clone), whose history this "
            f"one does not hold. {ask}"
        )


def _refuse_a_path_in_a_submodule_not_here(reader: GitReader, path: str, tip: str | None) -> None:
    """Exit 2 for a path in a submodule the analysed commit records but no directory holds.

    Not checked out, or in a bare repository, it has no files here, so
    `_refuse_a_path_in_another_repository` cannot see it.

    Raises:
        RepositoryError: If a prefix of `path` is a submodule in the tip's tree.
    """
    submodule = reader.submodule_holding(path, tip) if tip is not None else None
    if submodule is not None:
        raise RepositoryError(
            f"'{path}' is inside '{submodule}', a submodule, whose history this repository "
            "does not hold, and it is not checked out here. Ask its own repository."
        )


# An absolute path, POSIX or Windows, starting a word or after a quote or bracket.
# Reveille's messages quote paths, so a quoted one is taken whole, spaces and all.
_QUOTED_ABSOLUTE_PATH = re.compile(r"'(?:/|[A-Za-z]:[\\/])[^']*'")
_ABSOLUTE_PATH = re.compile(r"""(?:(?<=^)|(?<=[\s'"(]))(?:/|[A-Za-z]:[\\/])[^\s'")]*""")


def _without_local_paths(reason: str, directory: Path) -> str:
    """Return `reason` with paths under `directory` relative and any other absolute path hidden.

    A path on this machine can hold a login name, and the row is meant to be shared.
    """
    # Git for Windows writes `C:/a/b`, Python `C:\a\b`: both forms are taken.
    for root in {str(directory.resolve()), str(directory)}:
        reason = reason.replace(root + os.sep, "").replace(Path(root).as_posix() + "/", "")
    reason = _QUOTED_ABSOLUTE_PATH.sub("'(a path outside the directory)'", reason)
    return _ABSOLUTE_PATH.sub("(a path outside the directory)", reason)


def _as_shared(row: RepositoryActivity, path: Path, directory: Path) -> RepositoryActivity:
    """Return the row naming a linked worktree's main tree, with no path outside `directory`.

    As for `_without_local_paths`.
    """
    if row.reason is not None:
        row = replace(row, reason=_without_local_paths(row.reason, directory))
    main = main_worktree_of(path)
    if main is None:
        return row
    try:
        named = main.relative_to(directory.resolve()).as_posix()
    except ValueError:
        named = "(a path outside the directory)"
    return replace(row, worktree_of=named)


def _read_or_empty(
    reader: GitReader,
    since: datetime.date | None,
    until: datetime.date | None,
    exclude_authors: list[str],
    dated_until: datetime.date | None = None,
) -> list[Commit]:
    """Read a window's commits without line counts, or none if it holds none."""
    try:
        # Rows count authors only; co-authors matter only to which exclusions matched.
        return reader.read_commits(
            None,
            since,
            until,
            exclude_authors,
            line_counts=False,
            report_unmatched=False,
            co_authors=bool(exclude_authors),
            dated_until=dated_until,
        )
    except EmptyRepositoryError:
        return []


def _why_none_counted(
    reader: GitReader,
    exclude_authors: list[str],
    end: datetime.date,
    until: datetime.date | None,
) -> str | None:
    """Say why a repository with no commit counted is empty, when it has commits.

    The history is read as `summary` reads it: whole, with commits dated after the
    window's last day counted apart.

    Args:
        reader: The repository's reader.
        exclude_authors: As given.
        end: The window's last day.
        until: `--until` as given, or None for a window ending today.

    Returns:
        The reason, or None for a repository with no commit to count.

    Raises:
        RepositoryError: For a window ending today, if it has commits and none could
            be read, as in `summary`.
    """
    try:
        if until is not None and not reader.head_is_born():
            return reader.commits_on_another_branch()
        _read_or_empty(reader, None, None, exclude_authors, end)
    except ReveilleError:
        if until is None:
            raise
        # `--until` was read as asked; a later commit Git cannot read loses the
        # reason, not the row.
        return reader.commits_on_another_branch()
    if reader.commits_dated_after:
        return _dated_after_reason(reader.commits_dated_after, end)
    return reader.commits_on_another_branch()


def _dated_after_reason(dated_after: int, cutoff: datetime.date) -> str:
    """Say how many commits are dated after `cutoff` and how to count them, without a full stop."""
    later = "it" if dated_after == 1 else "them"
    return (
        f"{_count(dated_after)} dated after {cutoff.isoformat()}; "
        f"pass --until with a later date to count {later}"
    )


#: Areas whose earlier history is looked up for "active again", in one pass.
_MAX_AREAS_LOOKED_UP = 50


def brief_text(
    config: ReportConfig,
    from_revision: str | None,
    output_format: str,
    limit: int,
    on_notice: Callable[[str], None] | None = None,
    carried: Sequence[str] = (),
    authors_withheld: bool = False,
) -> str:
    """Say what changed since a point the caller names, in counts (ADR 0022).

    The point is a revision (`from_revision`), read by ancestry, or a date
    (`config.since`). Reads names and statuses, never line counts.

    Args:
        config: Validated configuration; output settings are unused.
        from_revision: A tag, branch or commit; None for `config.since`, or, with
            neither, the latest tag reachable on the branch.
        output_format: "json", "text", "markdown" or "line".
        limit: The most entries any list carries.
        on_notice: As for generate_report.
        carried: The options the suggested next brief repeats, as the caller gave them.
        authors_withheld: Whether `--exclude-author` was given and is not repeated.

    Raises:
        EmptyRepositoryError: If nothing changed after the point, or the current
            branch has no commits.
        RepositoryError: If the start point or the branch names no commit.
    """
    reader = GitReader(config.repo_path)
    if from_revision is None and config.since is None:
        # Settle the branch first, so "no tag" is never said for another reason.
        if config.branch is not None:
            reader.resolve_commit(reader.branch_revision(config.branch))
        _refuse_an_unborn_current_branch(reader, config.branch)
        # With --until, a tag after it would start the brief after its own end (ADR 0031).
        from_revision = reader.latest_tag(reader.branch_revision(config.branch), config.until)
        if from_revision is None:
            by = "" if config.until is None else f" on or before {config.until}"
            raise RepositoryError(
                f"The branch has no tag{by} to start from: give --from <revision> or "
                "--since <date>."
            )
        # Resolved as a tag: a tag named like a commit hash would resolve to that commit.
        from_commit: str | None = reader.resolve_commit(f"refs/tags/{from_revision}")
    else:
        # A revision that names nothing cannot run (exit 2), whatever the branch holds.
        from_commit = reader.resolve_commit(from_revision) if from_revision is not None else None
        _refuse_an_unborn_current_branch(reader, config.branch)
    # Between two commits no clock enters; a date point ends the window today, as summary does.
    cutoff = (
        _today()
        if from_commit is None and config.until is None and not config.deterministic
        else None
    )
    point = from_revision if from_revision is not None else str(config.since)
    try:
        commits = _read_noting_shallow(
            reader,
            on_notice,
            branch=config.branch,
            since=None if from_commit is not None else config.since,
            until=config.until,
            exclude_authors=config.exclude_authors,
            exclude_paths=config.exclude_paths,
            dated_until=cutoff,
            area_depth=config.area_depth,
            line_counts=False,
            from_commit=from_commit,
            name_status=True,
        )
    except EmptyRepositoryError as exc:
        # Name each limit set; any can be the cause.
        limits = [f"up to {config.until} (--until)"] if config.until is not None else []
        limits += [
            f"with {flag} applied"
            for flag, used in (
                ("--exclude-author", config.exclude_authors),
                ("--exclude-path", config.exclude_paths),
            )
            if used
        ]
        # A start dated after --until is allowed: dates need not follow the history.
        dated = reader.commit_date(from_commit) if from_commit and config.until else None
        late = dated is not None and config.until is not None and dated > config.until
        after = f" {point} is dated {dated}, after it." if late else ""
        if reader.commits_dated_after and cutoff is not None:
            after += f" {_dated_after_reason(reader.commits_dated_after, cutoff)}."
        raise EmptyRepositoryError(
            f"No commits since {point}{''.join(' ' + limit for limit in limits)}.{after}"
        ) from exc
    if reader.commits_dated_after and cutoff is not None:
        _notify(
            on_notice,
            f"{_count(reader.commits_dated_after)} dated after {cutoff.isoformat()} and not counted.",
        )
    if reader.is_shallow():
        _notify(on_notice, _SHALLOW_NOTE)
    tip = reader.resolve_head_sha(config.branch) or ""
    if from_commit is not None and not reader.is_ancestor(from_commit, tip):
        _notify(
            on_notice,
            f"{from_revision} is not an ancestor of the analysed branch; counted are the "
            "branch's commits not reachable from it.",
        )
    areas = sorted(reader.area_activity, key=lambda a: (-a.commits, a.area))
    previous = reader.last_changes_before(
        [a.area for a in areas[:_MAX_AREAS_LOOKED_UP]],
        config.branch,
        from_commit,
        config.since if from_commit is None else None,
    )
    facts = describe_range(commits, list(reader.file_stats), areas, reader.files_added, previous)
    tags = reader.tags_in_range(
        config.branch,
        from_commit,
        config.since if from_commit is None else None,
        config.until,
    )
    window = (facts.first, facts.last)
    metadata = reader.read_metadata(
        total_commits=facts.commits,
        unique_contributors=facts.people,
        analysis_since=window[0],
        analysis_until=window[1],
        branch=config.branch,
    )
    return Renderer.brief_text(
        facts,
        repository=(metadata.name, metadata.analysed_branch),
        point=(point, from_commit),
        tip=tip,
        tags=tags,
        output_format=output_format,
        limit=limit,
        until=config.until,
        carried=carried,
        authors_withheld=authors_withheld,
        excluded=(len(config.exclude_authors), tuple(config.exclude_paths)),
    )


def build_report_data(
    config: ReportConfig,
    on_progress: Callable[[ProgressEvent], None] | None = None,
    on_notice: Callable[[str], None] | None = None,
    *,
    line_counts: bool = True,
) -> ReportData:
    """Read the repository and assemble everything a report states.

    Arguments as for `generate_report`; `line_counts` False skips per-file line
    counts when nothing about lines is stated.
    """
    _logger.debug("pipeline start: repo=%s", config.repo_path)
    reader = GitReader(config.repo_path)
    stage_start = time.monotonic()

    _emit(on_progress, "Reading commit history", 0.0)
    # A default window ends today; later-dated commits are left out of every figure,
    # stated, and do not stretch it. `--until` is taken as asked; deterministic mode
    # closes on the last commit (ADR 0008).
    cutoff = _today() if config.until is None and not config.deterministic else None
    commits = _read_noting_shallow(
        reader,
        on_notice,
        branch=config.branch,
        since=config.since,
        until=config.until,
        exclude_authors=config.exclude_authors,
        exclude_paths=config.exclude_paths,
        exclude_commits=config.exclude_commits,
        dated_until=cutoff,
        # Collected only when enabled: the section names people (ADR 0013).
        area_depth=config.area_depth if config.area_authors_enabled else None,
        name_addresses=not config.hide_emails,
        line_counts=line_counts,
    )
    after_window = reader.commits_dated_after if cutoff is not None else 0
    if after_window and cutoff is not None:
        _notify(
            on_notice,
            f"{_count(after_window)} dated after {cutoff.isoformat()} and not counted. "
            f"Pass --until with a later date to include {'it' if after_window == 1 else 'them'}.",
        )

    window_end = cutoff if cutoff is not None else _resolve_window_end(config, commits)

    # The window starts no earlier than the first commit: days before it are not
    # quiet days. `requested_since` keeps what was asked for.
    first_commit = min(c.timestamp.date() for c in commits)
    window_start = max(config.since, first_commit) if config.since is not None else first_commit

    elapsed = time.monotonic() - stage_start
    stage_start = time.monotonic()

    _emit(on_progress, "Aggregating contributor statistics", elapsed, len(commits))
    # Aggregated over everybody, then split: `min_commits` decides who is
    # listed, not the population the figures (such as the Gini) describe.
    every_contributor = reader.aggregate_contributor_stats(
        commits=commits,
        min_commits=1,
    )
    contributor_stats = [
        stats for stats in every_contributor if stats.commit_count >= config.min_commits
    ]
    suppressed_contributors = [
        stats for stats in every_contributor if stats.commit_count < config.min_commits
    ]
    if suppressed_contributors and not contributor_stats:
        # Not a negative answer: the report is written, and its figures stand.
        busiest = max(stats.commit_count for stats in every_contributor)
        _notify(
            on_notice,
            f"No contributor has the {config.min_commits:,} commits --min-commits asks for "
            f"(the most is {busiest:,}), so the contributor table is empty. The figures "
            "still count everyone.",
        )

    elapsed = time.monotonic() - stage_start
    stage_start = time.monotonic()

    ranked_contributors: list[RankedContributor]
    if config.ranking_enabled and contributor_stats:
        _emit(on_progress, "Ranking contributors", elapsed)
        ranked_contributors = rank_contributors(
            contributors=contributor_stats,
            commits=commits,
            weights=config.ranking_weights,
            window_start=window_start,
            window_end=window_end,
        )
        elapsed = time.monotonic() - stage_start
    else:
        ranked_contributors = [
            RankedContributor(
                stats=s,
                composite_score=0.0,
                percentile=0.0,
                tier=0,
                tier_designation="--",
            )
            for s in contributor_stats
        ]

    _emit(on_progress, "Rendering report", elapsed)

    metadata = reader.read_metadata(
        total_commits=len(commits),
        unique_contributors=len(contributor_stats),
        analysis_since=window_start,
        analysis_until=window_end,
        branch=config.branch,
    )
    if config.title:
        metadata = replace(metadata, name=config.title)

    head_sha = reader.resolve_head_sha(config.branch)

    # Deterministic mode pins the timestamp to the latest commit date read, as
    # a reproducible build pins to SOURCE_DATE_EPOCH.
    if config.deterministic:
        head_commit_time = max(c.timestamp for c in commits)
        metadata = replace(metadata, generated_at=head_commit_time)

    shallow = reader.is_shallow()
    if shallow:
        _notify(
            on_notice,
            "This is a shallow clone, so only the history it holds is analysed and "
            "the window starts where that history does. Run `git fetch --unshallow` "
            "for the full history.",
        )
    replace_refs, graft_file = reader.history_not_followed()
    if replace_refs or graft_file:
        present = " and ".join(
            part
            for part in (
                _plural_refs(replace_refs) if replace_refs else "",
                "a .git/info/grafts file" if graft_file else "",
            )
            if part
        )
        _notify(
            on_notice,
            f"This repository has {present}, which `git log` follows and Reveille does not, "
            "so the history reported is the one the commit hashes name.",
        )
    provenance = replace(
        _build_provenance(config, head_sha, reader.mailmap_applied),
        commits_dated_after_window=after_window,
        commits_unreadable=reader.commits_unreadable,
        merge_commits_excluded=reader.merges_excluded,
        commits_excluded_by_id=reader.commits_excluded_by_id,
        shallow_clone=shallow,
        replace_refs_not_followed=replace_refs,
        graft_file_not_followed=graft_file,
        area_authors_enabled=config.area_authors_enabled,
        area_depth=config.area_depth if config.area_authors_enabled else None,
        limit=config.limit,
    )

    report_data = ReportData(
        metadata=metadata,
        provenance=provenance,
        ranked_contributors=ranked_contributors,
        commits=commits,
        file_stats=list(reader.file_stats),
        suppressed_contributors=suppressed_contributors,
        areas=list(reader.area_activity) if config.area_authors_enabled else [],
        co_authors_only=co_authors_only(commits),
    )
    if config.hide_emails:
        report_data = hide_emails(report_data)

    _logger.debug(
        "assembled report data: %d commits, %d contributors",
        len(commits),
        len(contributor_stats),
    )
    return report_data


def _emit(
    on_progress: Callable[[ProgressEvent], None] | None,
    stage: str,
    elapsed_seconds: float,
    items_processed: int | None = None,
) -> None:
    """Report `stage` starting, with the last stage's seconds and items, if anybody listens."""
    if on_progress is None:
        return
    on_progress(
        ProgressEvent(
            stage=stage,
            elapsed_seconds=elapsed_seconds,
            items_processed=items_processed,
        )
    )


def _note_cut_csv(
    config: ReportConfig, data: ReportData, on_notice: Callable[[str], None] | None
) -> None:
    """Say when --limit cut the CSV, which has nowhere to carry a total."""
    listed = len(data.ranked_contributors)
    if config.output_format == "csv" and config.limit is not None and listed > config.limit:
        _notify(
            on_notice,
            f"The CSV lists {config.limit:,} of {listed:,} contributors (--limit); "
            "the JSON states the totals.",
        )


def _note_ranking_limits(config: ReportConfig, on_notice: Callable[[str], None] | None) -> None:
    """Say what the score does not measure when it leaves in JSON or CSV.

    The HTML prints it beside the score and the JSON carries it as `ranking_notice`;
    a CSV has no place for it, and a reader of either file may never see the HTML.
    """
    if config.ranking_enabled and config.output_format in ("json", "csv"):
        _notify(on_notice, RANKING_LIMITS)


def unignored_report_note(config: ReportConfig) -> str | None:
    """Return a note when the written report is in the working tree and Git would add it.

    It holds contributors' names, and addresses unless `--hide-emails` is given. Only
    Git's "not ignored" gives a note; no answer, or a repository that cannot be read
    again, gives none.

    Args:
        config: The configuration the report was written with.

    Returns:
        The note, or None.
    """
    fmt = config.output_format
    written = config.output_path if fmt == "html" else config.output_path.with_suffix(f".{fmt}")
    try:
        ignored = GitReader(config.repo_path).ignores(written.name)
    except ReveilleError:
        return None
    if ignored is not False:
        return None
    return (
        f"'{written.name}' is in the repository's working tree and Git does not ignore it, so "
        "`git add -A` would commit it with the names it holds. Add it to .gitignore, or pass "
        "--output."
    )


#: Said when a shallow clone is read, since the history it does not hold is not counted.
_SHALLOW_NOTE = "This is a shallow clone, so only the history it holds is analysed."


def _refuse_an_unborn_current_branch(reader: GitReader, branch: str | None) -> None:
    """Raise when no branch is named and the current one has no commits.

    That is why nothing is counted, whatever the start point, so the reason names
    a branch or tag that has commits.

    Raises:
        EmptyRepositoryError: If `branch` is None and HEAD has no commit.
        RepositoryError: If HEAD names a commit that is missing: damaged, not unborn.
    """
    if branch is None and not reader.head_is_born():
        raise EmptyRepositoryError(reader.no_commits_reason())


def _read_noting_shallow(
    reader: GitReader, on_notice: Callable[[str], None] | None, **options: Any
) -> list[Commit]:
    """Read commits (`options` as for `GitReader.read_commits`), noting a shallow clone if none.

    Raises:
        EmptyRepositoryError: When none are found, after the note.
    """
    try:
        return reader.read_commits(**options)
    except EmptyRepositoryError:
        if reader.is_shallow():
            _notify(on_notice, _SHALLOW_NOTE)
        raise


def _notify(on_notice: Callable[[str], None] | None, message: str) -> None:
    """Pass one plain sentence to the caller, if anybody is listening."""
    if on_notice is not None:
        on_notice(message)


def _count(commits: int) -> str:
    """Return "1 commit is" or "N commits are", for a notice."""
    return "1 commit is" if commits == 1 else f"{commits:,} commits are"


def _resolve_window_end(config: ReportConfig, commits: list[Commit]) -> datetime.date:
    """Decide the closing date of the analysis window.

    Deterministic mode closes on the last commit, not today: today feeds the
    ranking's recency, so scores would change from day to day.

    Returns:
        An explicit `--until`, else the last commit date if deterministic, else today.
    """
    if config.until is not None:
        return config.until
    if config.deterministic:
        return max(c.timestamp.date() for c in commits)
    return _today()


def _plural_refs(n: int) -> str:
    """Return "1 replace ref" or "N replace refs"."""
    return f"{n:,} replace ref" if n == 1 else f"{n:,} replace refs"


def _today() -> datetime.date:
    """Return today's date in UTC, the zone every commit timestamp is read in."""
    return datetime.datetime.now(datetime.UTC).date()


def _build_provenance(
    config: ReportConfig,
    head_sha: str | None,
    mailmap_applied: bool,
) -> AnalysisProvenance:
    """Record what produced this report, and over what.

    Filters are recorded as requested, not resolved: only `requested_since`
    beside `analysis_since` tells a filtered report from an unfiltered one.
    `head_sha` is None if the ref cannot be resolved; `mailmap_applied` means a
    non-empty `.mailmap`.
    """
    return AnalysisProvenance(
        reveille_version=__version__,
        schema_version=SCHEMA_VERSION,
        head_sha=head_sha,
        requested_branch=config.branch,
        requested_since=config.since,
        requested_until=config.until,
        exclude_authors_count=len(config.exclude_authors),
        exclude_paths=tuple(config.exclude_paths),
        exclude_commits=tuple(config.exclude_commits),
        min_commits=config.min_commits,
        ranking_enabled=config.ranking_enabled,
        # Reporting weights that were never applied would be a false statement.
        ranking_weights=(config.ranking_weights.model_dump() if config.ranking_enabled else None),
        mailmap_applied=mailmap_applied,
        deterministic=config.deterministic,
    )
