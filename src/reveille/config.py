# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""Configuration model for Reveille report generation.

ReportConfig is the validated input from CLI to service, built from an optional
TOML file and flags; flags take precedence.
"""

from __future__ import annotations

import datetime
import errno
import json
import os
import re
import stat
import tomllib
from pathlib import Path
from typing import Any, Literal, TypedDict, cast

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from reveille.exceptions import ConfigurationError
from reveille.nofollow import open_not_following

OutputFormat = Literal["html", "json", "csv"]

# A full SHA-1 commit ID; SHA-256 repositories are refused before any read.
_FULL_COMMIT_ID = re.compile(r"[0-9a-f]{40}")


class RankingWeights(BaseModel):
    """Weights for the ranking composite score; they must sum to 1.0.

    The defaults are a documented judgement, not a derived model (reasoning in
    docs/USER_GUIDE.md). The composite measures volume and regularity of
    commits, not contribution.
    """

    commits: float = Field(default=0.30, ge=0.0, le=1.0)
    lines: float = Field(default=0.25, ge=0.0, le=1.0)
    consistency: float = Field(default=0.25, ge=0.0, le=1.0)
    recency: float = Field(default=0.20, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def weights_must_sum_to_one(self) -> RankingWeights:
        """Validate that the four weights sum to 1.0.

        Returns:
            This instance.

        Raises:
            ValueError: If the sum deviates from 1.0 by more than 1e-6.
        """
        total = self.commits + self.lines + self.consistency + self.recency
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                f"Ranking weights must sum to 1.0, got {total:.6f}. "
                "Adjust weights so that commits + lines + consistency + recency = 1.0."
            )
        return self


class ReportConfig(BaseModel):
    """Validated configuration for one report run.

    Raises:
        ValueError: If since > until.
    """

    repo_path: Path = Field(default=Path("."))
    output_path: Path = Field(default=Path("reveille-report.html"))
    title: str | None = Field(default=None)
    branch: str | None = Field(default=None)
    since: datetime.date | None = Field(default=None)
    until: datetime.date | None = Field(default=None)
    exclude_authors: list[str] = Field(default_factory=list)
    # Repository-relative paths left out of every figure, matched literally.
    exclude_paths: list[str] = Field(default_factory=list)
    # Full commit IDs left out of every figure, such as reformatting commits.
    exclude_commits: list[str] = Field(default_factory=list)
    min_commits: int = Field(default=1, ge=1)
    # Off by default because it scores named individuals (ADR 0010). Opt in with
    # --ranking or `[ranking] enabled = true`.
    ranking_enabled: bool = Field(default=False)
    ranking_weights: RankingWeights = Field(default_factory=RankingWeights)
    # Off by default and not implied by the ranking: it names people (ADR 0013).
    area_authors_enabled: bool = Field(default=False)
    area_depth: int = Field(default=3, ge=1, le=10)
    output_format: OutputFormat = Field(default="html")
    deterministic: bool = Field(default=False)
    # Bounds every list of people in JSON and CSV (ADR 0015); None keeps all.
    limit: int | None = Field(default=None, ge=1)
    # Replaces each address with a per-report token, for a shared report.
    hide_emails: bool = Field(default=False)

    @field_validator("exclude_paths")
    @classmethod
    def exclude_paths_must_be_repository_relative(cls, paths: list[str]) -> list[str]:
        """Normalise each excluded path and refuse one Git could not match as meant.

        Args:
            paths: The paths as given.

        Returns:
            The paths without trailing slashes or a leading `./`; spaces are kept, as
            a path may begin or end with one.

        Raises:
            ValueError: If a path is empty, absolute, climbs out with `..`, or
                carries a NUL character.
        """
        normalised: list[str] = []
        for raw in paths:
            path = raw.rstrip("/")
            while path.startswith("./"):
                path = path[2:]
            if not path.strip() or path == ".":
                raise ValueError(f"an excluded path is empty: {raw!r}.")
            if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
                raise ValueError(
                    f"an excluded path must be relative to the repository root, not {raw!r}."
                )
            if ".." in path.split("/"):
                raise ValueError(f"an excluded path must not contain '..': {raw!r}.")
            # Tabs and newlines are valid path bytes and every output escapes them;
            # NUL cannot be in a path or a Git argument.
            if "\0" in path:
                raise ValueError(f"an excluded path carries a NUL character: {raw!r}.")
            normalised.append(path)
        return normalised

    @field_validator("exclude_commits")
    @classmethod
    def exclude_commits_must_be_full_ids(cls, commits: list[str]) -> list[str]:
        """Refuse an ID that is not a full commit ID; return them normalised.

        Args:
            commits: The IDs as given.

        Returns:
            The IDs in lower case, without surrounding spaces or repeats.

        Raises:
            ValueError: If an ID is not a full 40-character hexadecimal commit ID.
        """
        normalised: list[str] = []
        for raw in commits:
            commit = raw.strip().lower()
            if not _FULL_COMMIT_ID.fullmatch(commit):
                raise ValueError(
                    f"an excluded commit must be a full 40-character commit ID, not {raw!r}; "
                    "`git rev-parse <revision>` prints it."
                )
            if commit not in normalised:
                normalised.append(commit)
        return normalised

    @model_validator(mode="after")
    def since_must_precede_until(self) -> ReportConfig:
        """Validate that since is not after until.

        Returns:
            This instance.

        Raises:
            ValueError: If since is later than until.
        """
        if self.since is not None and self.until is not None and self.since > self.until:
            raise ValueError(f"since ({self.since}) must be earlier than until ({self.until}).")
        return self


class ReportConfigKwargs(TypedDict, total=False):
    """Typed keyword arguments for ReportConfig, from TOML then flags.

    An absent key takes the field default; since and until, when present, are
    not None.
    """

    repo_path: Path
    output_path: Path
    title: str | None
    branch: str | None
    since: datetime.date
    until: datetime.date
    exclude_authors: list[str]
    exclude_paths: list[str]
    exclude_commits: list[str]
    min_commits: int
    ranking_enabled: bool
    ranking_weights: RankingWeights
    area_authors_enabled: bool
    area_depth: int
    output_format: OutputFormat
    deterministic: bool
    limit: int
    hide_emails: bool


#: Larger than any configuration a person writes; the file can come with a clone.
_MAX_CONFIG_BYTES = 1_048_576


#: The only date form taken; `date.fromisoformat` also reads `20200101` and ISO week dates.
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(text: str) -> datetime.date:
    """Return the date `text` names in the form YYYY-MM-DD, and in no other.

    Args:
        text: The date as given.

    Returns:
        The date.

    Raises:
        ValueError: If `text` is not a valid YYYY-MM-DD date.
    """
    if not _DAY.fullmatch(text):
        raise ValueError(f"not YYYY-MM-DD: {text!r}")
    return datetime.date.fromisoformat(text)


def output_path(text: str) -> Path:
    """Return the output path `text` names; only `-` itself means standard output.

    `Path` reads `./-` as `-`; such a spelling is made absolute so it names a
    file, not stdout.

    Args:
        text: The path as given.

    Returns:
        The path; `Path("-")` only for `-`.
    """
    path = Path(text)
    return Path(os.path.abspath(text)) if text != "-" and path == Path("-") else path


def _not_a_regular_file(path: Path) -> str:
    """Say that `path` is not read because it is not a regular file."""
    return (
        f"Configuration file '{path}' is not a regular file (a directory, a named pipe or "
        "a device), so it is not read."
    )


def _read_config_bytes(path: Path, *, follow_links: bool) -> bytes:
    """Read a configuration file that is a regular file of a plausible size.

    Opened non-blocking and checked on the descriptor, so a named pipe or device
    (`/dev/zero` behind a link) is refused rather than waited on or read without
    end. Without `follow_links`, a link at `path` is refused too.
    """
    if follow_links:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    else:
        descriptor = open_not_following(path)
    # Checked before `fdopen`, which refuses a directory's descriptor with an OSError.
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise ConfigurationError(_not_a_regular_file(path))
    with os.fdopen(descriptor, "rb") as handle:
        data = handle.read(_MAX_CONFIG_BYTES + 1)
    if len(data) > _MAX_CONFIG_BYTES:
        raise ConfigurationError(
            f"Configuration file '{path}' is larger than {_MAX_CONFIG_BYTES:,} bytes, more "
            "than any configuration a person writes, so it is not read."
        )
    return data


#: Every key Reveille reads, by table. Anything else in the file has no effect.
_KNOWN_KEYS: dict[str, frozenset[str]] = {
    "report": frozenset(
        {"title", "output", "branch", "since", "until", "format"}
        | {"deterministic", "hide_emails", "limit"}
    ),
    "filters": frozenset({"min_commits", "exclude_authors", "exclude_paths", "exclude_commits"}),
    "ranking": frozenset({"enabled", "weights"}),
    "ranking.weights": frozenset({"commits", "lines", "consistency", "recency"}),
    "areas": frozenset({"enabled", "depth"}),
}

#: Unknown keys named before the rest are only counted, to keep the note one line.
_UNKNOWN_KEYS_NAMED = 10


def _toml_key(key: str) -> str:
    """Return a key as TOML writes it: bare if possible, else quoted."""
    if key and all(c.isascii() and (c.isalnum() or c in "_-") for c in key):
        return key
    return json.dumps(key)


def _unknown_keys(raw: dict[str, Any]) -> list[str]:
    """Return each table and key in the file that Reveille does not read.

    Args:
        raw: The parsed document, its four tables already checked.

    Returns:
        Each unknown table as `[name]` and key as `[table] key`, in file order.
    """
    unknown: list[str] = []
    for section, table in raw.items():
        if section not in _KNOWN_KEYS:
            unknown.append(f"[{_toml_key(section)}]")
            continue
        for key, value in table.items():
            if key not in _KNOWN_KEYS[section]:
                unknown.append(f"[{section}] {_toml_key(key)}")
            elif section == "ranking" and key == "weights" and isinstance(value, dict):
                unknown.extend(
                    f"[ranking.weights] {_toml_key(name)}"
                    for name in value
                    if name not in _KNOWN_KEYS["ranking.weights"]
                )
    return unknown


def describe_unknown_keys(unknown: list[str]) -> str:
    """Return one sentence naming the keys a configuration sets that have no effect.

    Args:
        unknown: The keys, as `read_config_file` returns them; not empty.

    Returns:
        The sentence, naming at most ten keys and counting the rest.
    """
    named = ", ".join(unknown[:_UNKNOWN_KEYS_NAMED])
    rest = len(unknown) - _UNKNOWN_KEYS_NAMED
    if rest > 0:
        named += f" and {rest:,} more"
    return f"Reveille does not read {named}, so {'it has' if len(unknown) == 1 else 'they have'} no effect. Check the spelling."


def load_config_from_toml(path: Path) -> ReportConfigKwargs:
    """Load and flatten configuration values from a Reveille TOML file.

    Only keys present in the file are returned, so absent keys override nothing.

    Args:
        path: The TOML file.

    Returns:
        ReportConfig keyword arguments.

    Raises:
        ConfigurationError: If the file is missing, unreadable, not TOML, or invalid.
    """
    return read_config_file(path)[0]


def read_config_file(
    path: Path, *, follow_links: bool = True
) -> tuple[ReportConfigKwargs, list[str]]:
    """Load a Reveille TOML file and list the keys Reveille does not read.

    Args:
        path: The TOML file.
        follow_links: False to refuse a symbolic link at `path` itself.

    Returns:
        ReportConfig keyword arguments, and each unknown table and key. Unknown
        keys are not errors, so a file written for another version still runs.

    Raises:
        ConfigurationError: If the file is missing, unreadable, not TOML, or invalid.
    """
    try:
        # "utf-8-sig": an editor that writes a byte-order mark still wrote UTF-8.
        raw = tomllib.loads(_read_config_bytes(path, follow_links=follow_links).decode("utf-8-sig"))
    except FileNotFoundError as exc:
        raise ConfigurationError(f"Configuration file not found: '{path}'.") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigurationError(f"Configuration file is not valid TOML: {exc}") from exc
    except RecursionError as exc:
        raise ConfigurationError(
            f"Configuration file '{path}' is nested too deeply to be a configuration."
        ) from exc
    # Caught so they exit as configuration errors, not tracebacks with exit 1
    # ("negative answer").
    except UnicodeDecodeError as exc:
        raise ConfigurationError(
            f"Configuration file '{path}' is not UTF-8 text, which TOML requires."
        ) from exc
    except OSError as exc:
        if exc.errno == errno.ELOOP and not follow_links:
            raise ConfigurationError(
                f"Configuration file '{path}' is a symbolic link, which is not followed."
            ) from exc
        # Windows refuses to open a directory at all, so no descriptor is checked.
        if os.path.isdir(path):  # never raises, unlike Path.is_dir on 3.12
            raise ConfigurationError(_not_a_regular_file(path)) from exc
        raise ConfigurationError(f"Configuration file '{path}' cannot be read: {exc}") from exc

    for section in ("report", "filters", "ranking", "areas"):
        if not isinstance(raw.get(section, {}), dict):
            raise ConfigurationError(
                f"[{section}] in '{path}' must be a table of settings, not {raw[section]!r}."
            )
    parts: dict[str, Any] = {}
    parts.update(_parse_report_section(raw.get("report", {})))
    parts.update(_parse_filters_section(raw.get("filters", {})))
    parts.update(_parse_ranking_section(raw.get("ranking", {})))
    parts.update(_parse_areas_section(raw.get("areas", {})))
    return cast(ReportConfigKwargs, parts), _unknown_keys(raw)


def _parse_report_section(report: dict[str, Any]) -> dict[str, Any]:
    """Parse the [report] table.

    Args:
        report: The raw table.

    Returns:
        Partial ReportConfig kwargs.

    Raises:
        ConfigurationError: If a value has the wrong type or a date is not ISO 8601.
    """
    kwargs: dict[str, Any] = {}
    # Type-checked: `str()` on a table or array gives nonsense.
    for key, field in (("title", "title"), ("output", "output_path"), ("branch", "branch")):
        if key not in report:
            continue
        value = report[key]
        if not isinstance(value, str):
            raise ConfigurationError(
                f"Invalid '{key}' in the [report] section of the configuration "
                f"file: expected a string, got {type(value).__name__}."
            )
        if field == "output_path" and value.endswith(("/", os.sep)):
            # `Path` drops the separator, so the report would take the directory's name.
            raise ConfigurationError(
                f"[report] output {value!r} names a directory, not a file. Give a file name in it."
            )
        kwargs[field] = output_path(value) if field == "output_path" else value
    for field in ("since", "until"):
        if field in report:
            try:
                kwargs[field] = parse_day(str(report[field]))
            except ValueError as exc:
                raise ConfigurationError(
                    f"Invalid '{field}' date in configuration file: "
                    f"'{report[field]}'. Expected YYYY-MM-DD."
                ) from exc
            if field == "until" and kwargs[field] == datetime.date.max:
                # An inclusive end is read up to the next day, which does not exist.
                raise ConfigurationError(f"'until' must be before {datetime.date.max}.")
    if "format" in report:
        kwargs["output_format"] = cast(OutputFormat, str(report["format"]))
    kwargs.update(_parse_report_switches(report))
    return kwargs


def _parse_report_switches(report: dict[str, Any]) -> dict[str, Any]:
    """Parse the boolean and integer [report] keys, strictly.

    Args:
        report: The raw [report] table.

    Returns:
        The keys present, typed.

    Raises:
        ConfigurationError: If a value has the wrong type.
    """
    kwargs: dict[str, Any] = {}
    # Strict, like [ranking] enabled: bool("false") is True.
    for key in ("deterministic", "hide_emails"):
        if key in report:
            kwargs[key] = _strict_bool("report", key, report[key])
    if "limit" in report:
        kwargs["limit"] = _strict_int("report", "limit", report["limit"])
    return kwargs


def _strict_bool(section: str, key: str, value: object) -> bool:
    """Return a TOML boolean, refusing anything else.

    Args:
        section: The table the key is in, for the message.
        key: The key, for the message.
        value: The parsed value.

    Returns:
        The value.

    Raises:
        ConfigurationError: If not a boolean (a quoted "false" is truthy).
    """
    if not isinstance(value, bool):
        raise ConfigurationError(f"[{section}] {key} must be true or false, not {value!r}.")
    return value


def _strict_int(section: str, key: str, value: object) -> int:
    """Return a TOML integer, refusing booleans, strings and floats.

    Args:
        section: The table the key is in, for the message.
        key: The key, for the message.
        value: The parsed value.

    Returns:
        The value.

    Raises:
        ConfigurationError: If the value is not a whole number.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"[{section}] {key} must be a whole number, not {value!r}.")
    return value


def _parse_filters_section(filters: dict[str, Any]) -> dict[str, Any]:
    """Parse the [filters] table.

    Args:
        filters: The raw table.

    Returns:
        Partial ReportConfig kwargs.

    Raises:
        ConfigurationError: If a value has the wrong type.
    """
    kwargs: dict[str, Any] = {}
    if "min_commits" in filters:
        value = filters["min_commits"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigurationError(
                f"[filters] min_commits must be a whole number, not {value!r}."
            )
        kwargs["min_commits"] = value
    if "exclude_authors" in filters:
        authors = filters["exclude_authors"]
        # A bare string would be split into characters by `list()`.
        if not isinstance(authors, list) or not all(isinstance(a, str) for a in authors):
            raise ConfigurationError(
                f"[filters] exclude_authors must be a list of strings, not {authors!r}."
            )
        kwargs["exclude_authors"] = list(authors)
    if "exclude_paths" in filters:
        paths = filters["exclude_paths"]
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ConfigurationError(
                f"[filters] exclude_paths must be a list of strings, not {paths!r}."
            )
        kwargs["exclude_paths"] = list(paths)
    if "exclude_commits" in filters:
        commits = filters["exclude_commits"]
        if not isinstance(commits, list) or not all(isinstance(c, str) for c in commits):
            raise ConfigurationError(
                f"[filters] exclude_commits must be a list of strings, not {commits!r}."
            )
        kwargs["exclude_commits"] = list(commits)
    return kwargs


def read_commit_list(path: Path) -> list[str]:
    """Read commit IDs from a file in the format of Git's `blame.ignoreRevsFile`.

    One full commit ID per line; text from a `#` to the end of a line is a comment,
    and blank lines are skipped, as Git reads the file.

    Args:
        path: The file, such as `.git-blame-ignore-revs`.

    Returns:
        The IDs, in file order.

    Raises:
        ConfigurationError: If the file cannot be read, or a line holds anything but
            one full commit ID.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigurationError(f"cannot read the commit list {str(path)!r}: {exc}") from exc
    commits: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        value = line.split("#", 1)[0].strip()
        if not value:
            continue
        if not _FULL_COMMIT_ID.fullmatch(value.lower()):
            raise ConfigurationError(
                f"{str(path)!r} line {number}: expected one full 40-character commit ID, "
                f"not {value!r}."
            )
        commits.append(value)
    return commits


def _parse_areas_section(areas: dict[str, Any]) -> dict[str, Any]:
    """Parse the [areas] table.

    Args:
        areas: The raw table.

    Returns:
        Partial ReportConfig kwargs.

    Raises:
        ConfigurationError: If `enabled` or `depth` has the wrong type.
    """
    kwargs: dict[str, Any] = {}
    if "enabled" in areas:
        # Strict: "false" is a truthy string, and an accidental enable names people.
        value = areas["enabled"]
        if not isinstance(value, bool):
            raise ConfigurationError(
                f"[areas] enabled must be true or false, not {value!r}. "
                'Quoted values such as "false" are strings, and every '
                "non-empty string would count as true."
            )
        kwargs["area_authors_enabled"] = value
    if "depth" in areas:
        depth = areas["depth"]
        if isinstance(depth, bool) or not isinstance(depth, int):
            raise ConfigurationError(f"[areas] depth must be a whole number, not {depth!r}.")
        kwargs["area_depth"] = depth
    return kwargs


def _parse_ranking_section(ranking: dict[str, Any]) -> dict[str, Any]:
    """Parse the [ranking] table.

    Args:
        ranking: The raw table.

    Returns:
        Partial ReportConfig kwargs.

    Raises:
        ConfigurationError: If a value has the wrong type or the weights are invalid.
    """
    kwargs: dict[str, Any] = {}
    if "enabled" in ranking:
        # Strict, not `bool(...)`: `enabled = "false"` must never produce tiers.
        value = ranking["enabled"]
        if not isinstance(value, bool):
            raise ConfigurationError(
                f"[ranking] enabled must be true or false, not {value!r}. "
                'Quoted values such as "false" are strings, and every '
                "non-empty string would count as true."
            )
        kwargs["ranking_enabled"] = value
    if "weights" in ranking:
        w = ranking["weights"]
        if not isinstance(w, dict):
            raise ConfigurationError(
                f"[ranking] weights must be a table of named weights, not {w!r}."
            )
        for name in ("commits", "lines", "consistency", "recency"):
            # A TOML number only: `float(True)` is 1.0, and a quoted value is a string.
            if name in w and (isinstance(w[name], bool) or not isinstance(w[name], int | float)):
                raise ConfigurationError(
                    f"[ranking] weights {name} must be a number, not {w[name]!r}."
                )
        try:
            kwargs["ranking_weights"] = RankingWeights(
                **{
                    name: w[name]
                    for name in ("commits", "lines", "consistency", "recency")
                    if name in w
                }
            )
        except ValidationError as exc:
            # Pydantic's own text includes an input dump and a link to its site.
            errors = exc.errors()
            reasons = " ".join(
                f"{error['loc'][0]}: {error['msg']}."
                if error["loc"]
                else error["msg"].removeprefix("Value error, ")
                for error in errors
            )
            tail = (
                " Each weight must be a number between 0 and 1, and the four must sum to 1.0."
                if any(error["loc"] for error in errors)
                else ""
            )
            raise ConfigurationError(f"[ranking] weights is not valid: {reasons}{tail}") from exc
    return kwargs
