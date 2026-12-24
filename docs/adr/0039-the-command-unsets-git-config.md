# 0039 — The command unsets `GIT_CONFIG`

**Status:** Proposed (2026-12-24). Supersedes, in ADR 0036, the rule "The configuration Reveille
checks is the one Git reads" (its refusal) and the consequence that a set `GIT_CONFIG` cannot be
read.

## Context

`GIT_CONFIG` set in the environment makes `git config` read that one file in place of the
repository's, the user's and the system's configuration. Git's documentation says it has no effect
on other commands. Reveille's checks before a read (a partial clone, a working tree elsewhere, the
content filters `state` overrides) ask `git config`; its reads use `log`, `rev-list` and `status`,
which ignore the variable. With it set, the checks could miss what the reads would use.

ADR 0036 refused to run while it was set. The refusal is correct, but it stops every command for
a variable that only `git config` reads, and a person may have it set for reasons of their own.

## Decision

The `reveille` command removes `GIT_CONFIG` from its own environment before any command runs, so
every Git process it starts, `git config` included, reads the configuration Git's other commands
read. `GitReader`, used as a library without the command, still refuses while it is set.

## Consequences

- A command run with `GIT_CONFIG` set reads the repository as it would without it, and says
  nothing about the variable.
- Git processes the command starts never see the variable; it starts no other program that reads it.
- Code that uses `GitReader` directly must unset it itself, as the command does.

**Confirmation:** `test_git_config_variable_refused.py::test_with_it_set_the_repositorys_own_configuration_is_still_checked`
fails if the command stops unsetting it, and
`test_git_config_variable_refused.py::test_the_reader_alone_still_refuses_it` if the reader stops
refusing it.
