# 0036 — How Reveille runs Git

**Status:** Accepted (2026-12-24). Proposed 2026-12-23.

## Context

Reveille reads repositories it did not make. A repository's own configuration can name programs
Git starts on a read (`core.fsmonitor`, content filters, `gpg.program`), can make a read fetch
from the network (a partial clone), can make Git write (`git status` refreshes the index), and can
change what Git prints (`log.follow`, `diff.renames`, `i18n.logOutputEncoding`, `core.quotePath`).
Each of these has been decided in a separate record (0018, 0019, 0024) or in code alone. This
record collects the rules every Git call follows, so a new call is checked against one list.

## Decision

Every Git command runs through `GitReader`, in `adapters/git_reader.py`, under these rules.

- **No transport.** `GIT_ALLOW_PROTOCOL` is empty and `GIT_NO_LAZY_FETCH=1` on every call,
  including the checks made before a repository is opened. A partial clone is refused, since
  `GIT_NO_LAZY_FETCH` needs Git 2.44.
- **No writes.** `GIT_OPTIONAL_LOCKS=0`. No command that writes is run.
- **The objects the hashes name.** `GIT_NO_REPLACE_OBJECTS=1` and `GIT_GRAFT_FILE` set to the
  null device (ADR 0018).
- **Settings pinned on the command line**, where a repository could otherwise change them:
  `core.fsmonitor=false` and `log.showSignature=false`, so no program the repository names runs;
  `log.mailmap=false` with `mailmap.file` and `mailmap.blob` empty, since Reveille reads
  `.mailmap` itself; `diff.orderFile` set to the null device, since a FIFO there would block;
  `core.quotePath=true` and `i18n.logOutputEncoding=UTF-8`, so the output parses; and Git's
  defaults for `log.follow`, `log.showRoot`, `diff.renames`, `diff.algorithm`,
  `core.bigFileThreshold` and `trailer.separators`, each of which, set in a repository, changed a
  count.
- **Content filters.** `state` runs `git status`, which applies content filters. It overrides each
  filter the repository's local or worktree configuration names, and says which. When Git cannot
  report where a setting came from, or a name cannot be overridden, it compares no file contents
  and says so (ADR 0024).
- **A value is not read as an option.** A revision or ref a person or repository supplies that
  begins with `-` is refused before Git sees it, and revisions are passed after
  `--end-of-options`, except in the first step of resolving `brief --from` (see the 0022 drift
  note). `--end-of-options` needs Git 2.24; older Git is refused.
- **The configuration Reveille checks is the one Git reads.** `GIT_CONFIG` set in the
  environment makes `git config` read that file alone, so checks that ask it would not see the
  repository's configuration; Reveille refuses to run.
- **Bounded waits.** A Git command is stopped after 300 seconds, a history read after 300 seconds
  with no output, and `git status` after 120 (not on Windows), because a FIFO wherever Git opens a
  file makes it wait for ever.
- **A new or changed call is measured first**: in a scratch repository whose configuration names
  a marker program for each key above, the call must leave the marker absent and `.git`
  unchanged, while plain Git, as a control, starts it.

## Consequences

- A repository's own settings for the pinned keys are ignored: a repository with
  `diff.renames=false` is still read with renames detected.
- A program the user configured globally for these keys, such as an fsmonitor daemon, is not
  used either.
- Partial clones, SHA-256 repositories, Git before 2.24 and a set `GIT_CONFIG` cannot be read.
- Each rule costs a little on every call, and a new Git call costs a measurement before it is
  used.

**Confirmation:** `test_repository_config_programs.py::test_no_read_runs_the_signature_program`
fails if a read starts a program the repository names, `test_partial_clone.py` if a partial clone
is read, `test_replace_refs.py` if replace refs are followed, `test_git_config_variable_refused.py`
if `GIT_CONFIG` is accepted, and `test_repository_access.py` if older Git or a SHA-256 repository
is read.
