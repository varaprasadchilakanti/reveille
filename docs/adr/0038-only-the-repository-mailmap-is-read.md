# 0038 — Only the repository's own `.mailmap` is read

**Status:** Accepted (2026-12-24). Proposed 2026-12-23.

## Context

ADR 0002 makes `.mailmap` the first step of identity resolution. Git can take a mailmap from
three places: `.mailmap` at the top of the working tree, the file `mailmap.file` names, and the
blob `mailmap.blob` names, which a bare repository defaults to `HEAD:.mailmap`. A repository's
configuration can point `mailmap.file` at any file on the machine, including a named pipe that
blocks a read for ever, and a user's global `mailmap.file` would make the same repository group
authors differently on two machines. Reveille reads and parses the mailmap itself (ADR 0036 turns
Git's off), so which file it reads is its own decision. It was decided across releases and
recorded only in drift notes.

## Decision

- **The repository's own `.mailmap` only:** the working tree's, or in a bare repository the one
  committed at `HEAD`, as Git reads it there.
- **`mailmap.file` and `mailmap.blob` are not read.** When either names a mailmap other than the
  one read, every command that reads history warns once that it is not applied, so a difference
  from `git shortlog` is explained. A value that names the file read anyway is not reported.
- **A symbolic link is not followed**, as Git does not follow one; the `.mailmap` is then not
  applied, and the report's JSON says so in `provenance.mailmap_applied`. No warning is printed.
- **At most 1 MiB.** A larger `.mailmap` is not read, with a warning; a real one is kilobytes.

## Consequences

- A team that keeps its mailmap outside the repository, through `mailmap.file`, gets reports
  that do not apply it; commit the file as `.mailmap`, or copy it there before running.
- Reports of one repository group authors the same way on every machine.
- No file outside the repository is opened for identity, so a repository cannot use its
  configuration to make Reveille read one.

**Confirmation:** `test_other_mailmaps_named.py::test_each_key_set_is_named` fails if a setting is
passed over without a word, `test_bare_repository_mailmap.py` if a bare repository's committed
`.mailmap` is not read,
`test_documented_contracts.py::test_a_mailmap_that_is_a_link_is_not_applied_and_says_so` if a link
is followed, and `test_mailmap_bounds.py` if the size limit is lifted.
