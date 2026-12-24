# 0035 — Path and commit exclusions are recorded as given; author exclusions stay a count

**Status:** Accepted (2026-12-24). Proposed 2026-12-23. Partly supersedes ADR 0021 (its first decision, for paths and
commits).

## Context

ADR 0021 decided that exclusions are recorded as a count only, and that "the values are never
written to any output". Its reason was about people: writing down whom someone asked to leave out,
in a file meant to be forwarded, defeats the exclusion.

`--exclude-path` and `--exclude-commit` came later, and their values are written:
`provenance.filters.exclude_paths` and `provenance.filters.exclude_commits` in the report's JSON,
`repository.exclude_paths` and `repository.exclude_commits` in `summary`, the paths in the summary's
text and Markdown and in the report's HTML, and the number of listed commits in the HTML. ADR 0021
was never amended, so it no longer describes the program.

## Decision

- **Author exclusions stay a count.** `exclude_authors_count` only, as ADR 0021 decided.
- **Path and commit exclusions are written as given.** A figure with `vendor/` left out is a
  different figure; a reader who cannot see what was left out cannot tell it from a figure over the
  whole repository, and cannot re-run it.

## Consequences

- A listed commit ID leads anyone with the repository to that commit's author. Leaving out a
  person's commits by ID records more about them than `--exclude-author` does; to leave out a
  person, use `--exclude-author`.
- A path can carry a name (`docs/alice-notes.md`). It is written as given, like every path in the
  report.
- A report filtered by path or commit can be re-run from its provenance; one filtered by author
  still cannot.

**Confirmation:** `test_provenance.py::test_records_filters_as_stated_parameters` fails if an
author pattern is written, `test_path_history.py` and `test_exclude_commit.py` if the path or commit
values are dropped from the JSON.
