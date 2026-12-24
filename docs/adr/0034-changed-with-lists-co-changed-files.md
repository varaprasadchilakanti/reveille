# 0034 — `changed-with` lists the files that changed in the same commits as a path

**Status:** Accepted (2026-12-24). Proposed 2026-12-23.

## Context

Before finishing an edit, a person or a coding agent asks which other files usually change with
the one in hand: a test, a guard's allowlist, a document, a changelog. Nothing in Reveille answered
it. `who-changed` names people, which an agent should not act on, and in a repository with one
author it names the same person for every path.

Co-change, mined from version history, is an established answer: Zimmermann, Weissgerber, Diehl
and Zeller, "Mining Version Histories to Guide Software Changes" (ICSE 2004). It needs only which
paths each commit changed: no names, no messages, no file content.

Measured before building with `scripts/co_change_replay.py`, which replays history: for each of the
last 500 non-merge commits that changed 2 to 50 files, one changed file chosen at random was the
question, and the ten files that had changed with it most often in earlier commits were the answer.
Recall of that commit's other files, against the ten most-changed files overall as a baseline: 0.43
against 0.14 in pallets/flask at `49943b5a9441`, 0.43 against 0.15 in psf/requests at
`76dfda3dbbe3`, 0.38 against 0.23 in encode/httpx at `e347fb5e93b9`. On three small single-author
repositories it was 0.31 to 0.45 against 0.15 to 0.40. Ranking by Jaccard similarity instead of by
count was lower on all six.

## Decision

**`reveille changed-with <path>`** reads the commits in the window that changed the path, with every
filter of `summary` applied, then the names of every file each of them changed, in one `git log
--no-walk=unsorted --stdin --no-renames --name-only -z` with no pathspec, newest first as given. It
lists the other files, most shared commits first, then by path, each with its count and the most
recent shared commit.

- **A commit that changed more than 50 files is left out and counted**, counting the files
  `--exclude-path` leaves out. A reformat, a rename sweep or vendored code pairs every file with
  every other.
- **A shallow clone's oldest commit is left out and counted.** Its parent is not in the clone, so
  Git lists every file in its tree as changed.
- **A directory's own files are not listed** for a directory asked about; the root is refused.
- **Renames are not followed**, as in `who-changed`: a rename is a deletion and an addition.
- **No person, no line count, no content.** The text and the JSON carry the notice that files
  which changed together did not necessarily depend on each other.
- **Ranked by count.** Measured above; the simplest rule that did best.

## Consequences

- One more Git process than `who-changed`, listing names for the path's commits only.
- The answer is about the past. A file that started changing with the path last week ranks below
  one that stopped a year ago; `--since` narrows the window.
- On a small single-author repository the gain over "the files that always change" is small,
  because a changelog or guide changes in most commits; `--exclude-path` removes such a file.

**Confirmation:** `test_changed_with.py::test_files_are_ranked_by_the_commits_they_shared` fails
if the ranking changes, `test_a_commit_changing_more_than_the_limit_is_left_out` if large commits
count, `test_no_person_is_named_in_any_format` if a name or address appears, and
`test_cochange.py::test_a_directory_counts_nothing_inside_it_as_another_file` if a directory's own
files are listed.
