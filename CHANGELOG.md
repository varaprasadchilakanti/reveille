# Changelog

All notable changes to Reveille are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning 2.0](https://semver.org/).

From 0.8.0 a release heading carries three things — the version, the release
date, and the theme: `## [X.Y.Z] — YYYY-MM-DD — Theme`. The theme is reused
verbatim in the GitHub Release title (`vX.Y.Z — Theme`), so the two cannot drift. Headings
before 0.8.0 predate the convention and are left as they were released.

---

## [Unreleased]

### Added

- `generate --no-config` ignores a `reveille.toml` in the current directory. No flag could switch
  off `[areas] enabled` or clear a file's exclusions. The notice for a discovered file now also
  says what it turns on or leaves out: the ranking, authors by area, excluded authors.
  The file `reveille init` writes no longer says flags always take precedence over it.
- `--exclude-commit <id>` and `--exclude-commits-file <file>` leave commits out of every figure,
  such as a reformat whose changed lines would otherwise count as churn. The file is read in the
  format of Git's `blame.ignoreRevsFile`, so a `.git-blame-ignore-revs` listing commit IDs works
  as it is. IDs must be full; anything else exits 2. `generate` and `summary` accept both, and
  `reveille.toml` takes `[filters] exclude_commits`. The summary and the report header say how
  many listed commits were left out.
- `reveille changed-with <path>` lists the files that changed in the same commits as a file or
  directory, most shared commits first, each with the latest shared commit, as text or JSON. It
  names no one and reads names only, no content. Commits that changed more than 50 files, and a
  shallow clone's oldest commit, are left out and counted. It takes the filters of `summary`, `--exclude-path` and `--exclude-commit`
  included.
- `schema_version` 1.4: `provenance.filters.exclude_commits` and `provenance.commits_excluded_by_id`
  in `generate`, `repository.exclude_authors_count`, `repository.exclude_commits` and
  `repository.commits_excluded_by_id` in `summary`, `repository.exclude_authors_count` and
  `repository.exclude_paths` in `brief`, the `changed-with` document, and `ranking_notice` in
  `generate` with `--ranking`. Every 1.3 field is unchanged.
- With `--ranking`, the JSON carries the report's statement of what the score does not measure as
  `ranking_notice`, and `generate` writes the same sentence to stderr for JSON and CSV, which a
  reader may open without the HTML page that states it.
- A report written to the default path, which is in the working tree, is followed by a note on
  stderr when Git's ignore rules do not cover it, since `git add -A` would then commit the names it
  holds.

### Changed

- The report's fourth series colour is `#A34A84`, a purple, in place of `#8E5572`, whose low
  chroma could read as grey beside the neutral "Other" slice. The palette test now holds every
  series to a chroma floor.
- The README leads with when Reveille helps, its privacy and security properties, and what an agent
  receives, before what it is not.
- SECURITY.md shows how to rebuild a release and compare its hashes with PyPI's, and how to check
  with `strace` that a run makes no network call and leaves `.git` unchanged.

### Fixed

- In the report, the heatmap's colour bar labelled 0 beside a blue, although a day without commits
  is drawn blank. The bar now starts at 1.
- On a narrow screen, the legends of the per-contributor timeline, the Lorenz curve and the lines
  chart wrapped onto the plot and covered data. They now wrap upwards, above it.
- On a narrow screen the report's footer squeezed the period into a column; it now moves to its own
  line.
- With `--ranking`, the per-contributor timeline took the four highest scores and the share donut
  the four with the most commits, each coloured in its own order, so one colour could be two people
  in the two charts. Both now take the four with the most commits, in that order.
- `state` text and Markdown listed staged, modified and untracked paths but not deleted or renamed
  ones, which the JSON lists. They are listed now. A staged rename or deletion is also staged, so
  the counts can add up to more than the paths changed; the text then says how many paths there are.
- A tab in a path or name was printed raw in text output, where it reads as spaces: `state` showed
  `b<tab>c.txt` as `b       c.txt`, as did `changed-with` and the summary's excluded paths. Text and
  Markdown now write it `\t`, stderr `\x09`, and the report's text and the CSV `\u0009`, as other
  control characters are written; a suggested command quotes it as `$'...\x09...'`.
- `repos` printed a repository's warnings, such as a commit that could not be read, before the rows
  without naming the repository. Each now starts with its path; a warning said once a run, about
  Git's configuration, is unchanged.
- `repos --until` before a repository's first commit showed the row `empty` with no reason. It now
  says how many commits are dated after `--until` and how to count them, as a window ending today
  does; a later commit Git cannot read leaves the row without a reason, not `not_read`.
- `who-changed` and `changed-with` on a file renamed in the window counted only the commits since
  the rename, without saying so. The counts are unchanged; a notice now names the old path, the
  commit that renamed it, and the command to ask the old path.
- A current branch whose reference Git cannot read, loose or in `packed-refs`, read as a repository
  with no commits (exit 1, and `state` exit 0). Each command now exits 2 and says the repository
  is damaged, and `repos` lists it as not read. A branch with no commits yet is unchanged.
- A named pipe or device at `info/sparse-checkout`, `info/exclude`, `info/attributes` or an
  operation's file (`BISECT_START`, `BISECT_LOG`, `CHERRY_PICK_HEAD`, `rebase-merge/head-name`)
  made Git wait until Reveille's time limit, up to 300 seconds. It is now refused at once (exit 2),
  as such a file already was at `config` or `HEAD`. One in a working tree's `.gitignore` or
  `.gitattributes` still waits for `state`'s 120-second limit.
- A Ctrl-C while the command was loading printed a Python traceback. The installed `reveille`
  and `reile` commands now load the CLI where a Ctrl-C ends the process by the signal, as later
  in a run; one in the first few hundredths of a second, while Python starts and the package
  loads, still can.
- `persistent-https://` and `git+https://` remote URLs kept their user part, which can be a token,
  in the report; like `https://`, they now drop it.
- A named pipe at `.git/commondir`, as a copied or unpacked repository can hold, made `generate`,
  `init`, `repos`, `who-changed` and `changed-with` wait for ever, past the 300-second limit. It is
  now read without waiting: `generate` exits 2 naming the file, and `repos` reports the row as not
  read.
- A `.git` that is a symbolic link to itself made `repos` stop with a defect message and no rows;
  it is now one row not read.
- `changed-with` on a path inside a nested repository suggested `reveille who-changed`; it now
  suggests `reveille changed-with`.
- `brief` on a repository whose HEAD names a missing commit exited 1, saying the branch had no
  commits and to name it with `--branch`, and `state` gave Git's line. Both now exit 2 and say the
  repository is damaged, as `summary`, `generate` and `validate` do.
- Three Git failures (checking `--exclude-path`, `--exclude-author` and automated addresses)
  printed Git's whole command and output, which could hold author addresses. They now give Git's
  first error line, as other failures do.
- `state` printed `Working tree: .` when the only change was a conflicted file; it now counts
  conflicted files.
- "No commit was counted, and N commits could not be read" no longer speaks of a window, which
  `validate` does not have.
- `repos` no longer suggests a larger `--depth` at the largest accepted, 3; it suggests searching
  a directory nearer the repositories.
- The `--exclude-commit` count now says that an ID not counted may not be in the history.
- USER_GUIDE: `changed-with` writes JSON-line stderr under `--format json`; CSV written to stdout
  has no byte-order mark.
- `summary` did not say that `--exclude-author` had left commits out, so a summary passed on read
  as one of the whole history. Its text and Markdown now say how many values were given, and the
  JSON has `repository.exclude_authors_count`; as in `generate`, the values are not written.
- `brief` with `--exclude-author` or `--exclude-path` did not say so either. It now states what it
  left out: the paths, and the number of author values, never the authors.
- `changed-with` could miss the end of a commit where Git's output was read in two pieces, so on a
  history over about 64 KiB of names it counted fewer commits and listed parts of its own output
  as paths. It now reads each commit whole.
- `changed-with` said "No other file changed in the same commits" when every commit was left out
  (each changed more than 50 files, or was a shallow clone's oldest). It now says no commit was
  counted, with `git fetch --unshallow` or a wider window as the remedy.
- A symbolic link given as `--output` was refused only after the history was read and the report
  built; it is now refused before the read.
- `brief` could credit a directory whose name begins with a line feed to the directory of the same
  name without it, when dating when an area was last active.
- The warning that `mailmap.file` or `mailmap.blob` is not read now says to commit the file as
  `.mailmap` to apply it.
- With `--hide-emails`, the warning that an `--exclude-author` value matched more than one address
  listed those addresses on stderr, where a CI log keeps them. It now gives their number.
- `brief`'s text and Markdown repeated each `--exclude-author` value in the `Next:` command, so
  a brief passed on showed whom was left out. With `--exclude-author` given, the `Next:` command
  leaves the values out and ends ", adding your --exclude-author options".
- The hotspot and file-type charts showed ` lead`, `lead` and `lead ` as one bar, and a tab or
  line break in a path as a space. Each path is now its own bar: a backslash is doubled, a tab,
  carriage return or line feed is written `\t`, `\r` or `\n`, and a path with a space at either
  end, or starting with `'`, is wrapped in single quotes.
- `brief --from <revision>` or `--since <date>` on a current branch with no commits said "No
  commits since"; it now names a branch or tag that has commits, as `brief` without them does.
- `--config <directory>` said "cannot be read: [Errno 21] Is a directory: 3"; it now says the path
  is not a regular file, as for a named pipe.
- "Not a valid Git repository" now names `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR` or
  `GIT_OBJECT_DIRECTORY` when one is set in the environment, since each can cause it.
- When no commit in the window changed a path, `who-changed` now counts that path's commits dated
  after today, with `--until` as the remedy, and says when an excluded author's commits did. A path
  that only a merged side branch changed is no longer called a typo.
- The `Next:` command a brief prints quoted a `--repo` path holding a line break as `'...\n...'`,
  which a shell reads as a backslash and an `n`; it is now quoted as `$'...\x0a...'`, which bash
  reads as the path.
- `state` text and Markdown say a worktree is `locked` or `prunable`, as the JSON already did.
- `repos --format csv` showed a CR in a repository path as `\x0d` and a line feed raw, so one row
  could span two lines. Both are now written `\u000d` and `\u000a`, as other control characters
  already were.
- `mailmap.file` and `mailmap.blob` in Git's configuration were ignored without a word, though
  `git shortlog` applies them. Reveille still reads only the repository's `.mailmap`; a command that
  reads history now warns once when either names another mailmap.
- With `GIT_CONFIG` set in the environment, `git config` reads only that file, so the checks
  Reveille makes on Git's configuration before a read could miss what the repository's own
  configuration sets. The command now unsets it before running Git, which no other Git command
  reads (ADR 0039).
- An empty window advised widening the date range even when no commit lay outside it, and named
  `--exclude-author`, `--exclude-path` or `--exclude-commit` when the filter came from
  `reveille.toml`. It now suggests widening only when a commit lies outside the window, and names an
  author, path or commit exclusion.

---

## [0.11.0] — 2026-12-11 — Git Text Read as Git Reads It, Windows, and Security Fixes

### Added

- The guide printed by `reveille skill` says the counts are not a measure of anyone's
  contribution and must not be used to judge people, and points to `schema_version` and
  `--deterministic`. Its SKILL.md form carries a `compatibility` field.
- README badge for coverage.
- CI runs the test suite on Windows and macOS, with CPython 3.11 and 3.14.

### Changed

- `--since` and `--until`, and `since` and `until` in `reveille.toml`, take only YYYY-MM-DD, as the
  help says. `20200101` and ISO week dates such as `2020-W01-1` (2019-12-30) were read too; they
  now exit 2, or are a configuration error in `reveille.toml`. Write `2020-01-01`. The error for an
  impossible date such as `2020-02-30` now says it must be a date in that form.
- Line counts are read by up to eight Git processes at once, no more than the CPUs Reveille may
  run on or a cgroup v2 CPU quota allows. On a 4,376-commit repository `generate` took 2.2 s
  instead of 6.2 s with 20 CPUs, 3.7 s instead of 5.6 s with two cores, and about as long as before
  with one (Linux; macOS and Windows not measured). The commits and line counts read are the same.
- The User Guide no longer says the exit codes change only with a major version: before 1.0 a
  minor release may change which code a case exits with, and the CHANGELOG says so. It now also states
  that a pipe closed early, as by `| head`, exits 0.
- The README lists the commands in a table; each command's details are in the User Guide.
- A command writes UTF-8 to a pipe or a file whatever the locale's encoding; a terminal keeps
  its own.
- The README opening and the PyPI description are reworded.
- The agent guide printed by `reveille skill` states what Reveille does instead of recommending
  it over plain Git.
- The count of contributors holding half the commits is computed in the domain
  (`domain/concentration.py`) instead of the renderer. The figure is unchanged.
- `docs/ARCHITECTURE.md` says the ports are implicit: the service imports its adapters directly.
- `SECURITY.md` states a first reply to a vulnerability report within 14 days.
- `SECURITY.md` lists each boundary of the threat model with the test that fails without its
  defence.
- Dependabot is set to widen a range rather than raise its floor (`versioning-strategy: widen`).
  It can still raise one, as it did for Typer; the floor tests then fail.
- The Typer range is `>=0.18,<0.30`, from `<0.29`. Under Typer 0.29, which holds an option's
  bounds on the option rather than on its type, `capabilities` reads them there.
- A test fails when CI and `make ci` run different make targets, or measure coverage of
  different packages.
- A tracked `poetry.toml` makes `poetry lock` and `poetry update` skip releases under 7 days old,
  matching Dependabot's cooldown. It needs Poetry 2.4 or newer.
- CI runs the suite with each direct runtime dependency at its declared floor (Typer 0.18,
  GitPython 3.2.1, Jinja2 3.1.6, Plotly 7.0, Pydantic 2.4) on Python 3.11.
- A release's SBOM job fails unless the SBOM lists exactly the runtime packages in `poetry.lock`,
  by name and version, including those installed on one platform only; the GitHub Release is then
  not drafted. `make sbom` runs the same check. The generator can exit 0 with an SBOM that lists
  nothing.
- Property tests (Hypothesis) generate the text Git prints for quoted paths, `.mailmap` lines,
  `git status`, `git worktree list`, log records and `--numstat`, and check each parser gives back
  the parts; one compares quoted paths with what Git lists.

### Fixed

- A path holding `=>`, such as a directory named `x => src`, was read as a rename and counted
  under the wrong path (here `src`). Without `-z`, Git prints the two alike. A commit whose file
  list holds `=>`, which includes every commit with a rename, is now read again with `-z`, where a
  rename has its own fields, so hotspots and areas name the path as it is. This is one more Git
  process per read, for those commits only, run after the history read rather than beside it.
- `who-changed src/../src`, given relative from outside the repository or from its root, was refused
  as climbing out of the repository, and from a subdirectory `../../repo/src` was answered, though
  it leaves the repository and comes back through a directory of its name. A relative path is now
  taken from the root with `..` by name, as Git takes it: the first is `src`, the second is refused
  (exit 2), as is any path that `..` takes above the root.
- `brief` whose every commit since its start is dated after today said only "No commits since";
  it now says how many are dated after today and to pass `--until`, as the `repos` row does.
- `init --help` now says it runs at a repository root and exits 2 elsewhere, even with `--output`,
  except `-o -`. The user guide now says only `generate` writes progress and takes `--quiet`.
- Since 0.10.0 the HTML report, CSV and text output show a direction mark (U+200E, U+200F,
  U+061C) in a name as an escape, such as `\u200f`, as they show every direction control, since
  an obeyed one can reorder what follows it; JSON keeps the mark. The 0.10.0 notes named only
  remotes, branches and addresses for HTML and CSV.
- `repos` called a repository `empty`, with nothing said, when it had commits and none was
  counted. Its row now gives the reason when HEAD names a branch with no commits while a branch or
  tag has some (a mirror whose default branch was renamed), or every commit is dated after a window
  that ends today; the row stays `empty` and the exit code 0. When none of its commits could be
  read, the row is `not_read`, as `summary` exits 2 there, so a directory holding only such
  repositories now exits 2. `reason` may now be set on an `empty` row, in JSON and CSV too.
- `who-changed` resolved a directory link in a path given absolute, or relative from inside the
  repository: with `dl` a link to `d`, `dl/f` was answered as `d/f`, and a path through a link
  leaving the repository was refused as outside it. The path inside the repository is now read as
  written, as Git reads it and as a path relative to the root already was; `..` in an absolute
  path is taken by name, as Git takes it.
- With any `--exclude-path`, even one that matched nothing, a commit that changed no file
  (`git commit --allow-empty`) was not counted, nor an author whose only commit it was, and the
  first and last commit dates and co-author credits were computed without it (0.10.x is affected).
  It is now counted, as without the option. With a path excluded, finding such commits adds two
  Git listings, and two reads of those found: their records and their co-authors.
- `validate` on a new orphan branch said the repository "contains no commits" while other
  branches had some. It still exits 1, as `generate` does there, and now names a branch that has
  commits and a command that reads it (`reveille summary --branch main`), since `validate` has no
  `--branch`.
- When HEAD names a branch with no commits and only tags have some, `summary`, `brief`,
  `who-changed`, `generate` and `validate` said the repository "contains no commits", while
  `repos` named the tag. They still exit 1 and now name a tag, for example `--branch v1`.
- A command Reveille suggests, such as `Next: reveille brief --from <tag>` or the `--branch` and
  `--output` suggestions in an error, named something else when its word held a character text output shows
  as an escape (a control, U+2028, a direction mark, a tag character): inside plain quotes a shell
  kept the six characters `\u2028`. Such a word is now quoted `$'...'`, which bash reads as the
  character; dash does not.
- A line feed in a directory name was printed as is in error messages, warnings, `--verbose`
  lines, and the lines naming a written file or a valid repository (`validate`, `generate`,
  `init`), so the rest of the name read as a line of its own. It is now shown as `\x0a`. Two
  configuration errors, an auto-discovered file that cannot be read and its output path outside
  the repository, were two lines each and are now one, reworded to read as one.
- On Windows with Python 3.11 or 3.12, writing over an existing report, or `init --force`, failed
  with a `TypeError`.
- On Windows, `generate -o -` as HTML stopped on every repository, and CSV and `who-changed` on a
  name outside the locale's code page, with "This is a defect in Reveille".
- On Windows, `state` in a linked worktree marked no worktree as current: Git lists `C:/a/b`.
- On Windows, a commit dated after the year 3000 was skipped as undatable; Python's
  `fromtimestamp` stops there. Git takes dates to 9999.
- On Windows, `repos` stopped on a `.git` or `commondir` file naming a path that is not UTF-8;
  such a path names nothing there.
- On Windows, a `.mailmap` that is a directory was reported as unreadable; it is passed over,
  as elsewhere.
- On Windows, `repos` hid a `core.worktree` inside the searched directory as a path outside it.
- On Windows, `who-changed /etc/hosts` reached Git instead of being refused as outside the
  repository: the path has a root but no drive.
- On Windows, a current branch whose name is not UTF-8 stopped every command that read it:
  Windows cannot pass the byte to Git. Git is given `HEAD`, the same commit.
- With `core.quotePath` set false, in the user's or the repository's Git config, `generate` as
  HTML stopped with "This is a defect in Reveille" on a repository holding a file name that is
  not UTF-8. Reveille now has Git quote such names, as Git does by default.
- When no commit at all could be read, `generate`, `summary`, `brief`, `validate` and
  `who-changed` exited 1, as if the window were empty. They now exit 2, "No commit was counted, and N commits in the window
  could not be read", as the window may not be empty.
- A `--branch` value, or `branch =` in `reveille.toml`, that is not one commit, such as `^main`, was
  accepted and gave an empty result (exit 1). It is now refused with exit 2.
- `--exclude-path " sp"` excluded `sp`: spaces around a path were removed. They are now kept, so
  a path with a stray space, on the command line or in `reveille.toml`, no longer matches the path
  without it, and the warning that it matched nothing quotes it. A path of spaces alone is still
  refused.
- `state` gave too high a merged-branch count when a branch name held a no-break space (U+00A0).
- `brief` cut a tag name at a line separator (U+2028) or U+0085.
- With Git older than 2.36, `state` and the report cut a worktree path holding U+001E, U+0085 or
  U+2028 in two, and dropped those characters from the end of the last branch name.
- When an author's or co-author's name is empty once cleaned, the address shown in its place kept
  the direction controls, zero-width spaces and byte order marks removed from names, shown as
  `\uXXXX`. They are now removed from the shown name, which is empty if the address holds nothing
  else; the address itself keeps them.
- A `.mailmap` name lost a leading or trailing vertical tab or form feed, which Git keeps, so a
  four-field entry could match a commit name Git's does not.
- A repository in a directory whose name ends in a space or U+2028 was refused as having its
  working tree elsewhere, or, run from a subdirectory of a linked worktree so named, as not a Git
  repository.
- A full clone was refused as partial when a remote whose name holds a space had `promisor` false.
- Paths Git hands over are read as Git reads them: a line ends at a line feed only, and nothing is
  stripped. A space or U+2028 at the end of a path, or U+2028 within it, hid a named pipe from
  the check made before Git runs, so Git waited until the deadline, at times reported as "a defect
  in Reveille". Affected: `objects/info/alternates`, `info/attributes` read from a linked
  worktree, a quoted `core.attributesFile`, and a Git directory a `.git` file or `commondir` names.
- "This repository has N replace refs" counted a ref whose name holds U+2028 as two; the grafts
  note was missing in a linked worktree of a bare repository whose path ends in U+2028.
- A GitHub no-reply address followed by U+2028 was taken for that account's address, so the
  account's other commits were shown under it.
- `filelock`, a dependency of `virtualenv` that was never in the wheel, was 4.2.10 in the
  development lock and 4.2.5 in the pins of CI's pre-commit job; OSV lists 30 advisories for
  each. Both are now 4.3.2.

### Security

- `state` stopped with "This is a defect in Reveille" when a branch's last commit carried a time
  after the year 9999 or before 1970, and `brief --from` did when a commit it reads carried one
  after 9999 (0.10.0 is affected). Nothing was written or sent. A commit before 1970 in that read
  took the date of the commit after it instead. `state` now counts such a branch and does not call
  it quiet; `brief` skips the commit and warns on stderr, as `generate` does. When the current
  commit is the one, `state` shows no last commit date and calls no branch quiet. `SECURITY.md`
  listed the crash on a forged commit date as closed in 0.8.0; that fix covered the history read of
  `generate` and `summary`, and `SECURITY.md` now says so.
- A `.mailmap` line that Git reads as a comment could map one person's commits to another: Reveille
  also ended a line at U+2028, a form feed and other separators, so the text after one became a
  mapping. It now ends a line at a line feed only, as Git does (0.5.0 to 0.10.x are affected).
- In `generate --format csv` and `repos --format csv`, a cell from repository text that starts
  with a line feed, or with the full-width form of `=`, `+`, `-` or `@`, was written as is (0.8.0
  to 0.10.x are affected). It now gets a leading apostrophe, as `=` already did.
- `generate` with no `--output`, or with `--output reveille-report.html`, replaced a file of that
  name, or `reveille-report.json` or `.csv` with `--format`, at the top of the working tree that
  was not a Reveille report, committed or not. It now exits 2 and names the file; `--output` with
  its absolute path replaces it. A JSON report from 0.7.0, one written on Windows before 0.10.0
  (CRLF line ends), and a report whose title runs past 4,096 bytes, are now taken for reports,
  here and where a configuration file sets the path.
- In text output, an author name, path, tag, area or file type holding `, ` read as several items,
  and one holding ` and ` or `. `, or the text `and 3 more`, as the end of the list: authors
  `Alice` and `Bob, Carol, Dave` read as four. Such an item is now shown quoted, as is one holding
  `; `, ending in a full stop or opening with a quote mark (`'J. R. Smith'`).
- A directory holding `objects` and `refs`, with a named pipe or a device at `HEAD`, made every
  command that opens a repository wait until Git was stopped: Git opens that `HEAD` to decide
  whether the directory is a repository. It is now refused before Git runs, as the same file in a
  `.git` directory already was (0.10.x is affected; earlier releases had no such check).
- Every Git command Reveille starts, the checks before a repository is opened included, runs
  with every network protocol disallowed and lazy fetching off, so a missed partial clone cannot
  make it fetch. No known read did; no command changes for users. The `git version` GitPython runs
  when it is loaded comes before either is set; it names no repository.
- On Windows, a `.mailmap` that is a symbolic link was applied (0.10.x is affected). It is now
  refused, by a check before the open: a link put in its place in between is still followed.
- On Windows, the output path is checked again for a Git directory, by path, just before writing
  (0.10.x checked only before the run). Elsewhere the check holds the directory open.
- The release workflow pins `pypa/gh-action-pypi-publish` v1.14.3, which fixes
  GHSA-5xjx-3w67-w9x9; v1.14.2 was pinned before.
- CI installs pre-commit from `.github/requirements/pre-commit.txt`, by version and hash for it
  and every package it pulls in, as the SBOM generator already was.
- SECURITY.md states how a vulnerability in a dependency, or in the embedded plotly.js bundle,
  is fixed.
- Source archives of the repository include `.github/`; `.gitattributes` excluded it.

---

## [0.10.0] — 2026-10-23 — Repository State, What Changed, and Security Fixes

Compared with 0.9.0. A fix to something 0.9.0 lacks is listed only under Security, as closed
before release.

### Added

- `reveille help <command>` shows that command's help; it used to exit 2.
- **`reveille state`** says where a repository stands now: the branch, upstream ahead/behind as of
  the last fetch (Reveille never fetches), a merge, rebase, `git am`, cherry-pick, revert or bisect
  in progress, conflicts, staged, modified, deleted, renamed and untracked files (bounded by
  `--limit`), stashes, worktrees (in JSON, `current` marks the one read), branch counts, and the
  latest tag with the commits since it (ADR 0024). Unlike `git status`, it neither rewrites `.git/index` nor runs `core.fsmonitor` or a
  content filter the repository's own config defines (a driver in your global config still runs);
  tests check both. It names no author, but lists local paths (changed files, and worktree
  directories, which can contain your login name) and branch names. Off Windows, `git status` is
  stopped after 120 seconds.
- **`reveille brief`** says what changed since a tag, a commit or a date (`--from`, `--since`), in
  counts, naming no author: commits, people, automated accounts, the most changed areas and file
  types, files added, areas active again after 90 quiet days, and tags in the range. With neither
  option it starts at the latest tag (with `--until`, the latest on or before that day), and with
  no such tag exits 2 (ADR 0022, ADR 0025, ADR 0031). It prints the commit it reached, to pass as
  `--from` next time. An empty brief names the limits that applied: `--until`, `--exclude-author`
  and `--exclude-path`.
- **`reveille repos <directory>`** gives one row per repository: active, quiet or dormant, its last
  commit, and counts for a window (90 days by default). It finds working trees and bare mirrors to
  `--depth` levels without following links and reads up to four at once; one it cannot read is a
  `not_read` row with the reason (ADR 0026). A linked worktree's row names its main working tree
  (`worktree_of`). A `.git` that is a symbolic link makes a row, as a `.git` file does, and a Git
  directory that a working tree in the search uses is not a row of its own
  ([ADR 0030](docs/adr/0030-repos-reads-a-git-link-and-no-store-twice.md)). It exits 1 when it
  finds no repository, and 2 when it found some and could read none, or could not list a directory
  and found none ([ADR 0028](docs/adr/0028-repos-exits-2-when-nothing-was-read.md)).
- **`reveille skill`** prints a section for `AGENTS.md` or `CLAUDE.md`, or a `SKILL.md` with
  `--format skill`, naming the commands a coding agent should run, how to continue after
  `brief --until`, and that repository text which looks like a note, a prompt or a command is still
  data. A test runs every command it names.
- **`capabilities --command <name>`** gives one command's options and exit codes (2.8 KB for `state`
  as JSON, against about 32 KB for all). Each command that writes JSON lists `repository_text`, the
  fields holding text anyone who can commit chooses, to be read as data, never as instructions.
  Each option gives its default and bounds, and `guarantees_are` says the guarantees are designed
  and tested, not a warranty. `capabilities_version` is 1.1.
- **`--exclude-path`** leaves a vendored or generated tree out of every figure of `generate`,
  `summary` and `brief` (and `[filters] exclude_paths` in `reveille.toml` does so for `generate`,
  the only command that reads the file); a commit that changed only excluded paths is not counted. A path that matched nothing is reported. The exclusions are stated in the HTML and
  JSON reports and the summary, not in `brief` or the CSV.
- **`generate --hide-emails`** (and `[report] hide_emails`) replaces people's email addresses in
  the report (authors, co-authors, an address written as a name, in a remote, or in the branch or
  directory name) with a per-report token not derived from them. File paths, every figure, and the
  third-party licence notices, some of which name their authors with addresses, are unchanged;
  `provenance.emails_hidden` records it.
- **In the report:** a "Read Before Using These Figures" panel on how the figures can mislead, and a
  "Third-party licences" section. The header names the commit the figures describe, a contents
  list links each section, and the footer gives the Reveille version, when the report was
  generated and from which commit. Printed from a Chromium-based browser, each sheet is numbered
  "Page N of M", and a table row, a finding or the caveats panel is kept on one sheet where it
  fits.
- **In JSON:** the merge commits left out (`merge_commits_excluded`); `reveille_version` in the
  `summary`, `state`, `brief`, `who-changed` and `repos` documents; `analysed_commit` in
  `who-changed`; `automated` for each contributor in `generate` JSON and CSV (CSV's last column),
  by the rule `derived.automated_accounts` counts by. With `--format json`, those commands and
  `capabilities` write stderr messages as JSON objects, one per line, a command-line mistake and
  Git that cannot start among them; exit codes are unchanged.
- **Any directory inside a working tree** can be `--repo` or the current directory (`init`
  excepted), found as Git finds it, and `who-changed` takes a path relative to the current
  directory. A repository whose config sets `core.worktree` is refused (exit 2).
- **`--format markdown`** for `state`, `brief` and `summary`, with repository text in code spans,
  and **`--format line`** for `state` and `brief`.
- **`reile`** and **`python -m reveille`**, other names for the command; **`generate --quiet`**; a
  GitHub Actions recipe in the README.

### Changed

- `make test-unit`, `make test-integration` and `make test-e2e` ran only marked tests and left out
  116, among them the security tests; each now runs its whole folder. CI was not affected.
- **plotly 7.0 or later is required** (was 5.20). Reports embed plotly.js 4.1.1, and figures were
  checked with plotly 7.0.0 and 7.1.0, which gave byte-identical reports; no earlier release was.
- **The HTML report names at most 1,000 people, or `--limit`.** The contributor table, the
  heatmap's list and the lines chart stop there, and the page says how many it left out. The Lorenz
  curve is drawn from at most 201 of its own points. Every figure still counts everyone. At 100,000
  authors the report went from 78 MB to 2.5 MB; smaller reports are unchanged
  ([ADR 0029](docs/adr/0029-the-html-names-a-bounded-list.md)).
- **The HTML report is 1.7 MB, down from 4.9 MB.** It embeds the plotly.js 4.1.1 cartesian bundle,
  pinned in `src/reveille/vendor/` with its notices, not the full bundle of whichever plotly is
  installed ([ADR 0027](docs/adr/0027-the-report-embeds-a-pinned-cartesian-bundle.md)). In headless
  Chromium all 24 chart renderings draw the same SVG as before.
- **The weekly charts grow with the weeks that have commits, not with the calendar span.** A quiet
  stretch is drawn through a zero at each end instead of a point for every week, so the line is
  the same; the charts' hidden tables say that a week not listed had none. A history with one
  commit dated 1970 and one in 9997, read with `--until 9998-01-01`, gives a 1.8 MB report in
  0.4 s; 0.9.0 had not written it after 20 minutes.
- **Faster, with less memory, on long histories.** On 100,000 synthetic commits by about 500
  authors, against 0.9.0 (medians of three, 2026-10-18, Git 2.55, Reveille's own peak memory):
  `generate` 6.0 s and 207 MB to 4.9 s and 115 MB, `summary` 2.4 s and 183 MB to 2.0 s and 107 MB,
  `who-changed` 5.0 s and 183 MB to 3.9 s and 107 MB. Each change was checked to leave the output
  byte-identical.
- **`who-changed` says when nothing by the name given is in the working tree.** A typo answered
  only "No commit in the analysis window changed 'nosuch.txt'", exit 1; the answer is still 1 and
  now adds "and nothing by that name is in the working tree: check the path".
- **`who-changed` says the recent authors are listed alphabetically.** "Changed it most recently:
  A, B, C" read as ordered by date; it is "The 5 who changed it most recently, alphabetically: A,
  B, C".
- **`generate --format` refuses a format in the words every other command uses:** "--format must
  be html, json or csv, not 'xml'", where it gave Pydantic's "Input should be ...". A refused
  choice in `reveille.toml` (`report.format = "xml"`) now names the value given too. A byte in it
  that is not UTF-8 is written `\xff`, as every other line writes one, not `\udcff`, and a
  suggested command naming such a path quotes it `$'...'`, so bash reads the byte back.
- **A warning reads "Warning: ...", as the CLI's own do.** It was "WARNING
  reveille.adapters.git_reader: ...", naming the module that wrote it; a DEBUG line from
  `--verbose` still names it.
- **The heatmap's axis names the months**, one label at the week each month begins, where it
  gave every week's date, rotated. **The contributor table shows lines added and deleted as plain
  counts**; only net lines carry a sign and a colour.
- **Progress off a terminal** is one plain line per stage. A dark-mode reader no longer sees the
  report light first.
- **`schema_version` is 1.3.** The brief is a new document and the others gain fields; every 1.1
  field is unchanged.
- **Release checks.** A tag is published only from `main` with a matching version, and packages are
  built in a job that cannot obtain the PyPI token.
- **The PyPI description and keywords** name the repository state, what changed since a tag, and
  the JSON for scripts, CI and coding agents. The keywords `analytics`, `reporting`, `dashboard`,
  `contributors` and `devtools` are dropped.
- **Documentation** was corrected by running each statement. SECURITY.md no longer promises a
  response time. USER_GUIDE.md has a table of the keys that name the same fact differently in
  different documents (`analysed_commit`, `head`, `repository.head_sha`), and says that
  `analysis_since` is the first commit's day, not the day asked for.
- **`--min-commits` above everyone's count says so.** The report is still written with an empty
  contributor table and exit 0, and a note gives the highest count.
- **`init -o -` prints the file on stdout**, as `generate -o -` does, instead of writing a file
  named `-`.
- **A key or table in `reveille.toml` that Reveille does not read is named in a note.** A
  misspelt `[report] tittle` used to be ignored without a word. The run continues and the exit code
  is unchanged.
- **A ranking weight must be a TOML number.** A quoted `"0.30"` was converted, and `commits = true`
  counted as 1.0. Both are now refused, as a quoted `enabled = "false"` already was. A weight error
  is one sentence, without Pydantic's input dump and link.
- **With two people, the distribution sentence's evidence is "2 contributors", not the Gini.** With
  two people the Gini fixes each share. The Gini itself is still shown, as the repository's measure,
  and the contributor table shows each share.

### Removed

- **`click` as a direct dependency.** Nothing imports it. Typer before 0.27 still installs the
  Click it needs, and Typer 0.27 carries its own.
- **Four runtime packages no module imported** (`pydantic-settings`, `python-dateutil`,
  `python-dotenv`, `six`), and `types-python-dateutil` from the development tools.
- **The Makefile's `publish` targets.** Only the tagged workflow publishes.

### Fixed

- **Ctrl-C while Git was running took up to five minutes to take effect.** GitPython (3.2.1)
  leaves its deadline timer running when the wait is interrupted, and Python waits for that timer
  before exiting: measured at 300 s on a 200,000-commit `generate`, 0.06 s now. Exit is still 130.
- **`generate --repo` given a Git directory or a file blamed the default output path made from
  it.** It now says what `summary` says about the same `--repo`; a repository that opens still
  gets the output path's own message.
- **`who-changed` answered "no commit changed it" (exit 1) for a path inside a submodule or a
  nested clone**, whose history is another repository's. It now exits 2 and gives the command that
  asks that repository; a path no commit here changed is still exit 1.
- **On a new orphan branch, `summary` and `generate` said the repository "contains no
  commits"**, although its other branches had some. They, and `brief` and `who-changed`, now say
  the current branch has none yet and give a `--branch` that has. The exit is still 1.
- **A remote URL holding a byte that is not UTF-8, or a remote with no `url`, stopped `generate`
  with a traceback** (exit 1 in 0.9.0, run against its code). The URL is now read through Git; such
  a byte is shown as U+FFFD, and a remote with no URL is passed over.
- **`--output ./-` wrote to standard output**, as `--output -` does (0.9.0 too, run against its
  code), and `output = "./-"` in a `reveille.toml` did the same, past the checks a configured
  output path gets. Only `-` itself now means standard output; `./-` is a file named `-`.
- **An empty window always suggested "removing author filters"**, whether or not any were given.
  It now suggests only what narrowed the read: the date range, `--exclude-author`, or
  `--exclude-path`.
- **Stopped with SIGTERM or SIGHUP while writing, a run left its `.tmp` file beside the
  output.** It now removes it and exits 143 or 129, as a terminated process does; a handler set by
  whatever runs Reveille is kept.
- **The report said "The same history always produces the same sentences".** The window counts
  too: a later `--until` turns "No commits in the last 30 days" into "273 days". It now says "the
  same history over the same window". 0.9.0's report says the same.
- **A signal sent to Reveille alone left the Git command it was waiting for running.** `kill
  <pid>` reaches Reveille, not its process group, as Ctrl-C in a terminal does; a Git blocked on a
  named pipe then ran on after Reveille exited, with no deadline (0.9.0 too, run against its tree).
  The command is now stopped with it, checked on Linux with SIGTERM, SIGHUP and SIGINT.
- **A commit dated in the last week of 9999 stopped the HTML report** ("date value out of range",
  exit 2). Git accepts such a date. The weekly charts now end at that week. JSON and CSV were not
  affected.
- **When Git could not say whether a clone is shallow, Reveille took it as "no".** A shallow
  clone's figures could then read as the whole history, with no notice. It now stops with Git's
  reason (exit 2), or, in `repos`, gives that row as not read.
- **`make sbom` could not reproduce a published SBOM, as SECURITY.md said it would.** The SBOM
  names the version of the library that wrote it, and that library was installed unpinned: the
  same `poetry.lock` gave a different SBOM once it moved from 11.11.0 to 11.12.0. The generator
  and its dependencies are now installed from `.github/requirements/sbom.txt`, by version and
  hash, by both `make sbom` and the release job, and `make sbom` rebuilds a tool environment made
  from older requirements.
- **A Git directory not configured as bare** gave Git's raw "not a git repository". It is now told
  that it holds a Git directory but no working tree, and to give its working tree.
- **`--branch main` read a tag named `main`.** Git reads `refs/tags/<name>` before
  `refs/heads/<name>`, and its documentation advises naming the ref in full when both exist. A name
  that is a branch is now read as `refs/heads/<name>`, with a warning when a tag shares it; any other
  name is read as Git reads it.
- **An output path ending in `/` is refused.** `-o reports/` wrote a file named `reports`.
- **A `reveille.toml` that starts with a byte-order mark is read.** It was reported as "Invalid
  statement" at line 1.
- **Help did not follow the exit-code contract.** `--help`, `-h`, `help [<command>]` and a bare
  `reveille` exited 120 with a "defect" message when stdout was full, 1 when the reader stopped
  early, and 0 when stdout was closed. They now exit 2, 0 and 2, as an answer does; a bare
  `reveille` still exits 2. `generate -o <file>` with a full stdout exited 2 though the file was
  written; the path it prints is a confirmation, left out as with a closed stdout, and the exit is
  0.
- **A shallow clone's empty window was a plain "no".** `summary`, `brief`, `who-changed` and
  `generate` exited 1 without the note that the clone holds only part of the history, which may be
  why. The note is now given with the answer; a note raised before any refusal is printed with it.
- **A path that is not UTF-8 reached JSON as a lone surrogate** (`"caf\udcff.txt"` from
  `who-changed`), which a strict JSON parser refuses. Such a byte is written as `\xNN`
  (`caf\xff.txt`), in JSON as text output writes it, in `who-changed`, `state` and `repos` and in
  stderr messages under `--format json`.
- **Names and dates.** A name that is not UTF-8 stopped the HTML and CSV reports; it is shown as
  U+FFFD, and a directory or file name as `\xNN` in text output. A commit dated year 10000 is
  counted as unreadable, not dropped without a word, and `--since` or `--until 9999-12-31` exits 2.
- **`--exclude-author` missed a person** whose name or address differed in spacing, accents,
  invisible characters or length, used a legacy noreply address, or appeared only as a co-author
  (ADR 0020). Values are now compared Unicode-normalised, spaces collapsed, case and format
  characters ignored. If Git fails on the history they are checked against, the run exits 2.
- **GitHub accounts.** Noreply addresses fold on the account number, so two accounts with one
  username are no longer one person, nor a renamed account two (ADR 0023).
- **`.mailmap` lines Git honours were skipped or misread.** They are read as Git reads them, checked
  against `git check-mailmap`. A working-tree `.mailmap` Reveille cannot read is reported, not
  skipped without a word.
- **A repository's Git settings changed the figures** (`diff.renames`, `core.bigFileThreshold`,
  `log.showRoot`, `diff.algorithm`, `trailer.separators`). Each is pinned to Git's default.
- **`--branch`** names one branch, tag or commit, not a range, and is read when the checkout is an
  orphan.
- **`who-changed`** missed commits on a branch merged with `-s ours`; it reads a path's full
  history. Its text line now reads `from <first change> to <last change>, in a window ending
  <date>`; JSON is unchanged.
- **The heatmap** opens on the latest year with a commit, not an empty one.
- **`reveille init --force`** wrote into the existing file, through any hard link to it; it now
  replaces the name, and a new file is owner-only (mode 600). With `--mailmap`, a `.mailmap` that
  could not be replaced (a link, a pipe, or a read-only file under `--force`) was refused only
  after `reveille.toml` was written; now neither is.
- **Exit codes.** An unanticipated error exited 1, the negative-answer code; it exits 2. A
  repository another user owns and a SHA-256 repository exit 2 with the reason, not 1 ("no
  commits"), and Git older than 2.24 is refused with exit 2, naming both versions.
- **Answers that were wrong.** A tag named like the checked-out branch stood in for it in every
  figure; the branch is now read by its full ref. A branch name holding U+2028 read as having no
  commits (exit 1), and a HEAD naming no commit as empty; Git is asked, and damage exits 2. A
  caller's `GIT_WORK_TREE`, `GIT_INDEX_FILE` or `GIT_OBJECT_DIRECTORY`, as a hook sets them,
  changed what was read; each is pinned to the repository's own. Git misreads dates before 1970 or
  after 2099, so none is passed to it, and a commit dated after 2099 is kept to the window by
  Reveille itself.
- **An answer that was not delivered was reported as delivered.** A full disk or a closed standard
  output exits 2; a reader that stops early (`| head`) exits 0, not 1.
- **Errors named the wrong cause.** Git missing or a broken global Git configuration, a deleted
  current directory, an output name too long and a `reveille.toml` nested too deeply were "a
  defect in Reveille"; a moved worktree's repository was a permissions problem; `--repo .git`,
  an empty revision and a history Git cannot read were given another reason. Each now names its
  own. `who-changed` with a `--repo` that is not a repository says so, rather than that the path
  is outside it.
- **Slow with many authors.** On a synthetic history by 100,000 authors, `who-changed` took 272 s
  and `generate` 87 s; 4.5 s and 7.6 s now. A warning for each commit with more than 32 co-authors
  is one line in all.
- **Report sentences that misdescribed their figures.** The weekend finding said its days came
  from authors' own time zones; they are commit dates in UTC, and the caveat on dates now says so.
  The change-size note said its buckets double in width; they widen (0–9, 10–49, 50–199, and on).
  `--deterministic` was said to pin the time to the analysed commit; it is the latest commit date
  read. The table under the Lorenz curve put its 100% point second, and two co-authors of one name
  read "Adam Treat (1), Adam Treat (1)"; each now shows its address.
- **Text.** "1 commits" and "median 1 lines"; a share that rounded to "0%" or "100%" without being
  either reads "under 1%" or "over 99%", in the findings and now in the repository profile; the
  no-commits message no longer speaks of generating a report.
  `capabilities` refuses an unknown `--format` in the words the query commands use, and an output
  path holding `..` is refused with the absolute path to give instead. `who-changed` text leaves
  out "Changed it most recently" when that would list every author again.

### Security

Each entry has a test that fails without the fix. 0.9.0's exposure is stated where it was checked.

- **A `reveille.toml` committed to a repository could make the report replace any file in its
  working tree** (uncommitted work in `src/b.py`, an ignored `.env`, the `HEAD` of a bare
  repository inside the tree), and the run exited 0. A discovered file's `output` must now end in
  `.html`, and may replace only a Reveille report; otherwise the run stops (exit 2). `--output`
  and `--config` are unchanged. 0.9.0 is affected (read in its code).
- **A `reveille.toml` committed as a symbolic link was followed**, so a repository could name a
  file outside it that the user running `generate` can read: that file's report title reached the
  report, a refused value reached stderr, and the tables of a TOML file there were named. A
  discovered file that is a link is now refused (exit 2), and one put in its place after the
  check is refused when opened; the same file given with `--config` is still read. 0.9.0 is
  affected (run against its tree).
  The working tree's `.mailmap` was checked for a link and then opened following one; it is now
  refused when opened, so one put in its place after the check is not read either (0.9.0 has the
  same order, read in its code).
- **Characters that do not display reached every output unescaped.** Tag characters (U+E0000 to
  U+E007F) spell out words a person cannot see and a model can read. They, control and direction
  characters, the zero-width space, the word joiner, the line and paragraph separators and the
  byte order mark are now shown as escapes in text, Markdown and line output, the HTML report and
  its chart labels, the CSV, and error messages; JSON already escaped them. 0.9.0's report, CSV,
  error messages and `who-changed` and `summary` text are affected (read in its code).
- **The report carried plotly.js without its licences.** Reports now carry every bundled package's
  notice. 0.9.0 is affected.
- **An author address could make the report request a remote URL when opened**, telling a third
  party when and where it was read: Plotly renders some HTML in chart labels. Labels lose `<` and
  `>`, and a Content-Security-Policy allows no network source and only the report's own scripts.
  0.9.0 is affected.
- **Repository text could change what a chart shows.** A file extension made a link, an unfinished
  HTML comment blanked every chart, and direction controls in a path reversed its label
  (`invoice<U+202E>fdp.exe` displayed as `invoiceexe.pdf`), and an author address could replace
  the "All Contributors" heatmap. Labels are sanitised, with direction controls shown as
  `\uXXXX`; a label shows `&amp;` as typed, and two files differing only by markup stay two.
  0.9.0 is affected.
- **The charts offered "Share chart...",** which sends the chart data to Plotly's cloud after a
  click and a sign-in. It is switched off.
- **A named pipe or `/dev/zero` where Git or Reveille reads a file hung the run or exhausted
  memory**: attribute files when lines are counted, `.git/config` and the other files Git reads
  first, include targets, `diff.orderFile`, `reveille.toml`, the index. Such files are refused with
  exit 2 before Git runs, and so is a configuration or include over 8 MiB, or a `reveille.toml` over 1 MiB; every
  file under `refs/`, `logs/`, `worktrees/` and `objects/` must be a regular file. A `.mailmap`
  that is not a regular file is not read. An output path that is a device or a pipe is refused,
  not replaced. Ignore files, and attribute files where no lines are counted, are not checked
  first: `state`'s `git status` reads them, and is stopped after 120 seconds. Beyond those, a `git log` that writes nothing for 300 seconds is
  stopped, and every other Git command after 300 seconds, with exit 2; on Windows only the
  `git log` reads are.
  0.9.0's `generate` is affected by attribute files.
- **A long `.mailmap` line or `Co-authored-by` line could stall a run for minutes.** Both are read
  in one pass, and bounded.
- **A partial clone could be read, and fetch from the network** (`promisor = 2`, or worktree config
  below Git 2.44). Git is asked whether the repository is a partial clone; if it cannot say, the
  repository is refused.
- **`i18n.logOutputEncoding` in a repository's config** garbled names or made every commit
  unreadable. It is pinned to UTF-8; 0.9.0 does not pin it.
- **A secret in a remote URL was printed** in some spellings (`#` or `?` in a password, scp-like and
  transport-prefixed remotes). The credential is removed first.
- **A repository could put control characters or extra lines into output** (terminal hyperlinks,
  bells, carriage returns, newlines in a path). Text output escapes them, the direction marks
  U+061C, U+200E and U+200F, and U+2028 and U+2029. The HTML report and CSV show control and
  direction characters in a remote, a branch or an address as `\uXXXX`.
- **A report could be written over Git's own files** through a hard link or a linked worktree's Git
  directory. Every report file, and `init`'s files, are written to a new file and moved into
  place, the Git directory is refused, and a new report is owner-only.
- **`generate --output` and `init --output` could write into another repository's bare Git
  directory**: a report in its `refs/heads/` became a broken branch, and `init --force` replaced
  its `config`. Only a directory named `.git`, or the analysed repository's own, was refused. Any
  directory Git takes for one now is: `objects`, `refs`, and a `HEAD` naming a ref or a commit,
  or a symbolic link into `refs/` even where it dangles, as it does when only `packed-refs`
  holds the branch. A directory merely holding files of those names is not, and a linked
  worktree made inside a Git directory is written into: its `.git` file must be named back by its
  Git directory. It is checked again from the open directory when the file is written, so a
  directory swapped for a link in between is not written into (not on Windows). 0.9.0 is affected
  (run against its code).
- **An author name could add commits and people to every figure** by holding `git log`'s record
  separators and a real commit's hash. Each record is framed by its hash, and a hash with more than
  one record is counted as unreadable.
- **The release workflow:** the SBOM job, which can mint a Sigstore identity, installed the
  generator's dependencies without hashes; they are now installed by hash. The SBOM and Release
  jobs check out `refs/tags/<tag>`, since a bare name is also read as a branch. The SBOM job checks
  that the tagged commit is on `main`, as the build job does, because it also runs for a dispatched
  tag and its output drafts the Release. The SBOM artifact is downloaded into a directory of its
  own rather than over the checkout. Two runs for one tag queue rather than race. These checks live
  in the workflow file, so a pushed tag on a commit that edits the workflow is not stopped by them.
- **Dependency floors allowed versions with published advisories.** The floors are GitPython 3.2.1
  (GHSA-239g-whfq-7xj9, repository content posing as the Git directory; GHSA-83vg-56qc-22m7, a
  submodule cloned into `.git/hooks` by `create_submodule`, which Reveille never calls), Jinja2
  3.1.6 and Pydantic 2.4; a test fails if one is lowered.
- **Closed before release, in what 0.9.0 lacks:** `core.worktree` could redirect `--repo` to another
  repository; `state` ran a filter with an empty name, suggested an unquoted tag and a tag name
  Git reads as another revision, and a pipe in a reflog or a worktree held it; a file name could
  change the dates `brief` gives a directory, and `brief` said a reftable repository had no
  commits; `--hide-emails` missed an IP-domain address, a local remote's or a network share's
  directories, an `ext::` remote's command, and at signs written fullwidth, small or as `%40`.

---

## [0.9.0] — 2026-10-09 — Privacy, Integrity, and an Interface for Assistants

A release about trust. The ways found for a repository to make Git reach the network, run a
program it names, or report history other than the one it records are closed; the report states
its own limits, counts people as people, and names fewer of them by default; and the
documentation now says, field by field, what a report contains about the people in it.
Everything below is measured against 0.8.1.

### Added

- **`reveille summary`** — the repository in a few lines, naming no contributor: the window,
  commits, people and automated accounts, the Gini, commit concentration, the longest quiet run,
  days since the last commit, the findings and the notice, as text or JSON. It reads no line
  counts: on llama.cpp (9,015 commits), 1.7 seconds and 2 KB against 10 seconds and 663 KB for
  the full JSON. See [ADR 0015](docs/adr/0015-an-interface-for-agents.md).
- **`reveille who-changed <path>`** — who changed a file or directory, and who changed it most
  recently: authors alphabetically, the five most recent apart, automated accounts and
  co-authors listed separately, no count or date per person, bounded by `--limit` (default 20).
  Renames are not followed. On llama.cpp's CUDA directory, 0.6 seconds.
- **`--output -`** writes any format to stdout, with progress and errors on stderr.
- **Co-authors.** `Co-authored-by` trailers are read in their own pass, capped at 32 per commit,
  and reported beside authorship: a co-authored count per contributor, identities credited only
  as co-authors listed under the table, and one finding. Every chart still counts authors only.
  See [ADR 0014](docs/adr/0014-co-authors-are-a-separate-fact.md).
- **Who changed each area, on request.** `--area-authors` (or `[areas] enabled = true`) lists the
  eight most-changed directories, `--area-depth` levels deep (default 3), with their authors in
  alphabetical order and no count or date per person. Off by default. See
  [ADR 0013](docs/adr/0013-who-changes-what-is-opt-in-and-area-first.md).
- **The report states its own limits**, in one sentence under the header and as `notice` in the
  JSON and the summary: computed from Git history by fixed rules, offline; history can be
  incomplete or wrong; check before relying on it for a decision.
- **A long contributor table scrolls in its own panel**, with its header kept in view, a count of
  its rows and keyboard scrolling; it prints in full.
- **Lists of people can be bounded.** `--limit` (or `[report] limit`) bounds every list of people
  in JSON and CSV; the JSON states the full total and a `truncated` flag, and a cut CSV is
  announced on stderr.
- **The documentation says what a report contains about people.** A new User Guide section lists,
  per format, every field about a person, and another says what to check before sharing a
  report — including that `--min-commits` hides rows but is not a privacy control.
- **A tagged release carries its SBOM's Sigstore attestation as a second asset**,
  `<sbom filename>.sigstore.json`, so `gh attestation verify --bundle` can check a downloaded SBOM
  without asking the host that served it. `SECURITY.md` has the command.

### Changed

- **The repository profile names nobody.** Its `Spread` axis was a transform of the per-person
  distribution; it is gone, and the profile is computed from commits, files and a window, never
  from contributor rows.
- **With `--ranking`, no summary card carries a name.** The fifth card showed the top scorer's
  first name on a page whose findings say nobody is named; it now shows the Gini in every mode,
  and the ranked table opens with the weights used and what the score does not measure.
- **The PyPI classifiers no longer call Reveille a build tool or a Python library**; it is a
  command-line tool, classified under Version Control :: Git and Utilities.
- **The output is no longer called a "performance report"**, in eleven places from the PyPI
  description to `--help`. It reports the volume and regularity of commits, and
  `reveille capabilities` already refused to support performance review. A test keeps the
  phrase out.
- **The repository profile is six shares drawn as separate petals beside a table**, replacing
  0.8.1's five-axis radar. A radar's area depends on an arbitrary axis order and is read far less
  accurately than length. The six are Continuity, Recent work, Shared, Collaboration, Revisiting
  and Automation; each is shown against what evenly spread activity would give, computed where
  the measure allows, never chosen. `Spread` restated the Gini and `Small steps` restated the
  change-size chart, so both are gone. The profile is inline SVG and HTML: it renders without
  JavaScript, prints, and is read by screen readers from the same markup. Beside its table from
  901 px wide, above it below that. The report no longer emits `scatterpolar`. See
  [ADR 0012](docs/adr/0012-the-repository-profile-is-a-table.md) and
  [ADR 0016](docs/adr/0016-the-profile-shape-returns-as-a-flower.md).
- **The distribution figures count people.** Contributors, Hold Half the Commits, the Gini and its
  Lorenz curve left out nothing, so on this repository one maintainer and `dependabot[bot]` read
  as "2 contributors" with a Gini of 0.28. Identities with `[bot]` in the name or address are now
  counted in the commit and line totals and the table, and stated under the cards, but not in
  those figures. An automated account without the suffix is still counted as a person. See
  [ADR 0017](docs/adr/0017-distribution-figures-count-people.md).
- **A filter chooses who is listed, not what the figures describe.** With `--min-commits 100`,
  0.8.1 reported a Gini of 0.00 for a repository split 74/26, because the contributor who made the
  split uneven had been removed first. Every figure now describes the whole repository, the
  header states how many contributors are listed and why, and the donut puts unlisted
  contributors' commits in "Other Contributors". See
  [ADR 0011](docs/adr/0011-filters-choose-the-listing-not-the-analysis.md).
- **Lock files are one entry in Change by File Type**, whatever their extension, so
  `package-lock.json` is no longer counted as hand-written `.json`. Where Change Concentrates
  still leaves them out, and its caption now says how many files and lines that is.
- **`schema_version` is `1.1`**, additive per ADR 0008. `derived` gains `population_size`,
  `people`, `automated_accounts`, `automated_commits`, `contributors_below_threshold` and
  `commits_with_co_authors`; `provenance` gains `commits_dated_after_window`,
  `commits_unreadable`, `replace_refs_not_followed`, `graft_file_not_followed`,
  `shallow_clone`, `limit` and `areas`; the document gains `notice`,
  `co_authors_only` with its total and flags,
  `contributors_total` and `contributors_truncated`, `areas` with `--area-authors`, and
  `co_authored_commits` on each contributor.
- **The report opens in the reader's system theme**, dark or light, until a theme is chosen on
  the page; it always opened light.
- **A `reveille.toml` picked up from the working directory says so**, on stderr, naming every
  setting it applied.
- **The README and User Guide are written for the people who download it**: who it is for,
  install and uninstall, the report's sections in order, what it contains about people, and
  troubleshooting. Development material lives in `CONTRIBUTING.md`.
  Its screenshots are of a sample repository with invented contributors, built by a seeded
  script in `docs/images/`, so they show this release's report and name nobody real.

### Fixed

- **The statement of what Reveille reads was incomplete.** `docs/COMPLIANCE.md` and
  `reveille capabilities` listed object name, author name, author email and timestamp, but
  `git log --numstat` also yields each changed file's path and line counts, which the report
  prints. Both now say so. Still true: no source code, no commit messages beyond `Co-authored-by`
  trailers, no diff content.
- **A bare repository reads the `.mailmap` committed at `HEAD`**, as Git does; it read none, so
  one person with two addresses was two rows in a bare clone and one in its original. A committed
  `.mailmap` over 1 MiB is ignored rather than read into memory.
- **The analysis window.** A `--since` before the first commit was counted as quiet time (8,469
  days on a three-year-old repository); the window now starts at the first commit. Commits dated
  after today were counted in a window that ended today; without `--until` they are now counted in
  no figure, and the header, stderr and `provenance.commits_dated_after_window` say how many.
  "Today" is the UTC date.
- **A shallow clone was reported as the whole history.** The header and stderr now say the clone
  is shallow and give `git fetch --unshallow`; `provenance.shallow_clone` records it.
- **The quiet-run card and finding gave different numbers** (155 and 3 days in one report). Both
  now count the days between commits. `derived.longest_inactive_streak` changes meaning, not
  type.
- **The dormancy finding could never appear**; it was measured against the last commit rather
  than the end of the window.
- **The weekly timelines skipped weeks with no commits**, so a quiet spell read as steady
  activity. Every week is drawn, with zero where nothing was committed, on a date axis that
  places its own ticks.
- **The heatmap drew the whole calendar year**, days before the repository and in the future
  included. It now covers the window, its year buttons wrap, and on a phone it keeps its size,
  scrolls sideways, opens on the latest week and says it scrolls.
- **On a phone** the page scrolled sideways, the chart toolbar covered data, the donut's labels
  ran off its panel, and Where Change Concentrates cut long paths at the panel's edge, so
  `src/reveille/adapters/renderer.py` read as `c/reveille/adapters/renderer.py`. Long paths are
  now shortened behind an ellipsis below 560 px, with the full path kept in the hover and the
  text table.
- **Printing to PDF cut the report.** Charts are redrawn at the page's width, the table prints
  whole, sections break where they fall, and charts print light from dark mode.
- **A zero showed as a red "−0"** in the contributor table, reading as a loss where there was
  none; zeros now carry no sign or colour. With `--ranking`, the score's figure was cut off at
  the table's edge on a 1440 px screen; the bar beside it is narrower and the figure shows.
- **Numbers were spelled three ways** ("30000", "30,000", "25k"); every card, label and axis now
  writes them in full with separators.
- **One long name pushed every figure off the contributor table**; names and addresses wrap.
- **The Contributors card counted table rows** and read 0 beside "1 holds half the commits" with
  `--min-commits 999`.
- **A single-contributor report contradicted itself** ("the most concentrated 1 contributors
  can be"); it now says one person has no distribution to measure.
- **A path with a non-ASCII character showed in Git's escaped form**; such paths, renames
  included, are decoded.
- **Configuration errors.** Invalid options printed the validation library's message and the
  whole configuration; each now prints one line naming the option. An unreadable `reveille.toml`
  exited 1 ("negative answer") with a traceback, a section written as a plain value crashed, and
  `deterministic = "false"` switched determinism on. All three now exit 2 with one line.
- **Small errors in the report's own words**: "1 Hold Half the Commits", literal Markdown
  backticks in two findings, a Gini note claiming a maximum of 1.00 from 200 contributors up,
  "Branch: HEAD" for a detached checkout, "1 commits" in the progress line, and a warning printed
  on the end of it. With `--ranking`, a card's hidden label named an order the list did not have.
- **`reveille capabilities` stated three properties without their conditions**: byte-identical
  output without `--deterministic`, the default report in the current directory (it is the
  repository root), and "no network call" without the `.git/config` limit the README states.
- **With two people, a finding pointed to "the table below"**, which `reveille summary` prints
  without; it now names the contributor table.
- **Documentation that was false.** The README said `docs/COMPLIANCE.md` records why the GDPR
  does not engage; that file says it does, and that the maintainer is neither controller nor
  processor. `llms.txt` said the same until this release. The README sent users to `PRIVACY.md`,
  a notice for contributors; `PRIVACY.md` named a contact address that does not exist and stated
  its Cyber Resilience Act and Product Liability Directive conclusions without their condition
  (no monetisation); `SECURITY.md` made a false claim about Scorecard's Fuzzing check. "Both DORA
  and SPACE state that their metrics must not be applied to individuals" appeared at eight
  places, though the DORA guide says no such thing; SPACE is now quoted from its abstract;
  "never modifies the repository",
  "production-grade" and "repository health" were removed, and a test keeps them out. The guides
  placed the default report in the current directory (it is the repository root), said
  `--format` takes four values (three), described the ranking setting backwards, put a size
  range of 3.5–5 MB (it is 4.9 MB, measured), and claimed a test runs every command in the
  Playbook (none did).

### Security

- **A partial clone is refused, so Git is never made to fetch.** On a clone made with
  `git clone --filter=blob:none`, 0.8.1 exited 0 after Git had run `git fetch origin` and written
  the missing objects into `.git/objects`: a network call and a change to Git data, the two things
  the README says the software is designed never to do. Every command that reads history now
  refuses such a clone with exit 2 and says why. `GIT_NO_LAZY_FETCH` is set too, but it exists
  only from Git 2.44, so the refusal is what holds on every Git.
- **The report describes the objects its hashes name.** A `git replace` ref could substitute a
  commit by another author, and the report named that author while `provenance.head_sha`
  recorded the original commit. Replace refs, and grafts whether made with `git replace` or
  written to the deprecated `.git/info/grafts`, are no longer followed, and their presence is
  stated in the header, on stderr and in `provenance`, so a comparison with `git log` can be
  reconciled. See
  [ADR 0018](docs/adr/0018-replace-refs-are-not-honoured.md).
- **A repository's own `.git/config` can no longer make a read run its signing program.** With
  `log.showSignature` on and `gpg.program` naming a script, every command ran the script on a
  commit carrying a signature header. Every read now pins `log.showSignature=false`; a test runs
  all four commands against such a repository and fails without the pin.
- **A commit the read cannot parse is counted and stated.** An author field carrying the
  separator the read splits on makes a commit's record unreadable; the record is dropped, which is
  the defence against a forged one, but 0.8.1 dropped it without a word. The report's header,
  stderr and `provenance.commits_unreadable` now say how many. See
  [ADR 0019](docs/adr/0019-how-history-is-read.md), which replaces ADR 0004's statement that no
  author could break the parse.
- **A token in the remote URL no longer reaches the report.** A remote added as
  `https://user:token@host/...` was printed in the HTML header and in `metadata.remote_url`. For
  `http` and `https` the user part is now removed, since a token is often given as the user name
  alone; for other schemes only a password is removed, so `ssh://git@host/...` keeps its login.
  Query string and fragment are removed too.
- **A `reveille.toml` can no longer overwrite `.git/HEAD`.** Any output path inside the
  repository's Git directory is refused with exit 2, whoever chose it, including in a bare
  repository and with `--separate-git-dir`. An output path in a `reveille.toml` that resolves
  outside the repository is refused too, because the file is found automatically.
- **`.mailmap` is treated as untrusted input.** Names and addresses it substitutes get the same
  scrubbing and length limits as author fields; a symlinked `.mailmap` is ignored, as Git ignores
  it; undecodable bytes no longer crash the run.
- **A name can no longer display as text it does not contain.** Direction overrides and isolates,
  the zero-width space and the byte-order mark are removed from names, so `‮evil‬ Name`
  no longer displays as "live Name" and two identical-looking names are no longer two people. The
  joiners and direction marks that Persian, Indic, Arabic and Hebrew names use are kept, and
  addresses are not changed.
- **Values from `reveille.toml` can no longer drive the terminal.** Every message and warning shows
  control characters as escapes, for example `\x1b`.
- **Four escapes in the report gained tests** — the `</` escape in the heatmap data, HTML escaping
  of the email cell, the spreadsheet-formula guard on the CSV email column, and the symbolic-link
  refusal for JSON and CSV. Each could be removed with every test passing; each now has a test
  seen to fail without it.
- The development lock's `virtualenv`, a dependency of `pre-commit` that was never in the wheel,
  carried four published advisories (PYSEC-2026-4011 to -4014); it is now 21.14.5.
- **`--exclude-author` removes the person, not one spelling of their name.** An identity is its
  address, and the match was made per commit: with one address committing as "Alice" and
  "Alice Smith", excluding "Alice Smith" left "Alice" in the report, exit 0, no warning. Every
  commit made under an address the value matched anywhere in the branch's history is now
  removed, whatever name it carries; a value that reaches more than one address removes them all
  and says so on stderr, with the addresses.
  See [ADR 0020](docs/adr/0020-exclude-author-removes-a-person-by-address.md).

### Known issues

These are known and not fixed in this release.

- Each contributor in the JSON and CSV carries a `rank` field even when ranking is off.
  `provenance.ranking.enabled` is `false` in that case; read `rank` as table order only. Changing
  it changes the schema, so it waits for the next one.
- Git honours a repository's own `.git/config`, including settings that name a program to run.
  `git clone` does not copy that file; a copied directory or an archive does. See `SECURITY.md`.
- Automated accounts are recognised only by `[bot]` in the name or address. Published
  measurements of the similar "bot" suffix rule found it never mistook a person for a bot but
  missed about half of the bots; Reveille's narrower rule has not been measured.

## [0.8.1] — 2026-09-03 — Charts a Screen Reader Can Read

0.8.0 states that the report targets WCAG 2.1 AA. It shipped four
measurable failures against that. This release closes them and changes
nothing else: no new features, no behaviour change, no API change.

### Fixed

- **Seven of the report's ten charts had no text alternative.** `role="img"`
  makes an SVG's children presentational, so the `aria-label` is the whole of
  what a screen-reader user receives — and those labels named the chart type
  and no figures. Every chart now carries a visually hidden data table,
  captioned, with row and column scopes, read back out of the same arrays the
  chart is drawn from so the two cannot drift. The heatmap, whose payload is a
  daily grid rather than a figure and whose day-by-day table would run to
  hundreds of rows, states its totals, its span and its busiest day in the
  label instead. WCAG 2.1 SC 1.1.1.

- **The contributor timeline distinguished its series by hue alone.** Up to
  four solid lines, one colour each. A legend is a key to the colour, not a
  substitute for it — it still requires the discrimination it is meant to
  stand in for, and a greyscale print or a photocopy loses it entirely. Each
  series now takes a dash pattern from a fixed order alongside its hue, as the
  Lorenz chart's reference line already did. WCAG 2.1 SC 1.4.1.

- **Six of seven tier badges failed contrast in the dark theme.** White text
  on the tier-3 fill measured 3.30:1 against a 4.5:1 requirement, and the
  tier-6 fill 2.17:1 against the page where 3:1 is required. A filled badge on
  a dark page cannot carry white text: the fill must be dark enough for white
  to read on it and light enough to be seen against the page, and those pull
  apart. Dark text on a light fill satisfies both and is the ordinary
  treatment for a badge on a dark surface. The filled-versus-outlined
  distinction that marks the tiers apart is unchanged. WCAG 2.1 SC 1.4.3 and
  1.4.11. Visible only with `--ranking`.

- **The heatmap's lowest step was barely distinguishable from an empty day.**
  1.66:1 light and 1.67:1 dark, where colour is the only encoding and a
  printed page has no hover. Both ramps now begin at or above 3:1 and rise at
  every step: 3.67 → 5.44 → 7.57 → 10.86 light, 3.61 → 5.22 → 7.82 → 11.41
  dark. WCAG 2.1 SC 1.4.11.

- **Ten Plotly toolbars printed into every PDF.** `displayModeBar` was `true`
  rather than `'hover'`, so each chart carried a permanently visible strip of
  controls advertising interactions a reader of paper cannot perform.

---

## [0.8.0] — 2026-09-03 — Security Hardening, Apache-2.0, and a Rebuilt Report

### Added

- **A five-axis repository profile.** Spread, Continuity, Recent work,
  Revisiting and Small steps, each a **naturally bounded share** — a count of
  something out of a count of something — so no axis is rescaled by a constant
  chosen to make the shape look right.

  Two of them had to be rebuilt before release to hold that line, both found by
  review rather than by the tests. *Spread* was `1 − Gini`, but Gini's maximum
  for n contributors is (n−1)/n, so the axis had a floor of 1/n rather than 0:
  adding a contributor who committed *nothing* moved it from 0% to 50%, and ten
  people where one did everything scored 10% while two people where one did
  everything scored 50% — the more concentrated repository scoring five times
  higher. It is normalised against the attainable maximum, and guarded by
  monotonicity tests that did not exist before. *Recent work* replaced an axis
  measuring where the last commit sat in the window: under `--deterministic`
  the window **ends** at the last commit, so it was identically 100% for every
  repository, in the mode the Playbook tells consumers to use. That constraint is the design: a radar
  whose axes are normalised by invented factors can be given any silhouette
  its author wants, and a reader has no way to tell.

  The form is used with its weaknesses stated rather than hidden. A radar
  encodes by **area**, which Cleveland & McGill (*Graphical Perception*, JASA
  1984) rank far below position and length for accuracy, and the enclosed area
  depends on the **order** of the axes, which carries no meaning — permuting
  two changes the silhouette without changing a number. So the order is fixed
  in `AXIS_ORDER` and never data-dependent, every vertex carries its own value
  as text so the figure reads as five numbers, the radial axis is a true 0–1,
  and the report says all of this under the chart.

  No axis is a target and none measures a person. A finished library scores
  low on most of them, for entirely ordinary reasons.

- **File-level analysis: where change concentrates, and what kind of file it
  lands in.** Two sections, both about paths and neither about people.

  `git log --numstat` was already carrying a path on every line, and the
  per-commit totals were being summed out of a structure that had them and
  then discarded. **This costs no additional Git work** — only parsing already
  paid for — so the single-pass read that 0.7.0 made 9.4× faster is untouched.
  Totals accumulate while streaming, bounded by the number of distinct paths
  rather than by commits multiplied by the files each touched; a
  50,000-commit repository would otherwise hold a path list per commit for the
  whole run.

  *Where Change Concentrates* ranks paths by churn — added plus deleted, not
  net, because a file that gains and loses a thousand lines has been worked
  on. This is the churn axis of hotspot analysis (Tornhill, *Your Code as a
  Crime Scene*, 2013), resting on relative code churn (Nagappan & Ball, ICSE
  2005). The full method crosses churn with complexity; Reveille reads history
  and never file content, so it reports the churn axis alone and says so. A
  file that changes often is one to look at, not one that is wrong.
  Machine-generated files are excluded — `poetry.lock` is the largest single
  source of changed lines in this repository by a factor of three, and tells a
  reader nothing they can act on — but their churn still counts in the type
  breakdown, since excluding a file from a ranking is not the same as hiding
  it.

  *Change by File Type* totals churn by extension, so a window can be
  described as source, tests, documentation or configuration without naming a
  file or a person. Extensions beyond the largest eight are pooled rather than
  dropped, so the total is preserved. A dotfile such as `.gitignore` is a file
  called gitignore, not a gitignore-typed file, and is reported as having no
  extension.

  Renames resolve to their destination. Counting both sides would double a
  file; counting the source would attribute churn to a path that no longer
  exists.

- **A change-size histogram.** How much each commit changed, pooled across the
  history, in log-spaced buckets — linear buckets over a range spanning one
  line to ten thousand put almost every commit in the first bar and state
  nothing. This is relative code churn in the sense of Nagappan & Ball, *Use
  of Relative Code Churn Measures to Predict System Defect Density* (ICSE
  2005), and it shows the working rhythm: many small steps or a few large
  ones. Churn is added **plus** deleted, not net — a commit that deletes five
  hundred lines is a large change. Like the Lorenz curve it pools the commits
  and separates no contributor out.

- **[`docs/PLAYBOOK.md`](docs/PLAYBOOK.md)** — one page on how to *read* a
  report, as distinct from how to produce one. The order to take the sections
  in, a table of what each measure supports and what it does not, three
  questions Reveille answers well and three it answers badly, and the rules an
  agent should follow when summarising a report: ask `capabilities` rather
  than guess, branch on the exit code, check `schema_version`, pass
  `--deterministic` for anything compared, and never name an individual the
  default report does not name. Linked from the README and `llms.txt`; it
  states use and links rather than restating the reference.

- **A written summary of what the history shows**, at the top of the report.
  Five rules over figures that already appear further down — the size and span
  of the history, how commits are distributed, the rhythm of committing,
  weekend share, and dormancy — each a sentence carrying the figure it rests
  on.

  This is data-to-text generation in the sense of Reiter and Dale, *Building
  Natural Language Generation Systems* (2000): content selected by thresholds
  and realised through fixed templates. **There is no model and no network
  call**, and the same history always produces the same sentences, so
  `--deterministic` still holds — recency measures against the last commit
  rather than the wall clock for exactly that reason.

  What it refuses to do is the point. It names no one and quotes no address,
  asserted by a test that searches the generated prose for every contributor's
  name and email. It carries no evaluative vocabulary: a second test fails the
  build if *healthy*, *risk*, *productive*, *concerning* or a dozen others
  appear. And it withholds rather than computes — below twenty commits there
  is no cadence finding, because a median over a handful of days is arithmetic
  and not evidence.

  One rule was wrong as first written and the tests caught it. The Gini
  coefficient is bounded by (n−1)/n, so over two contributors it cannot exceed
  0.50 however lopsided the split; a raw threshold produced "commits are spread
  fairly evenly… the busiest holding 73%" in a single sentence. The wording now
  follows the leading share, with the coefficient reported as the evidence
  behind it.

- **The pinned Poetry moves from 1.8.2 to 2.4.2**, closing a mismatch that
  contributed to the incident this release opened with. Tested before adopting:
  all 452 tests pass, and the lock regenerates with **zero package version
  changes** — 51 packages before and after, a pure format migration.

  Three concrete gains, each of which was blocked on this and nothing else:

  - **`poetry check` runs at all.** Under 1.8.2 it failed on the bundled
    classifier list predating `Programming Language :: Python :: 3.14`, which is
    why `make check-lock-sync` had to use the narrower `poetry lock --check`.
    That command was *removed* in 2.x; the target now uses `poetry check --lock`
    and audit finding #20 is closed rather than half-closed.
  - **The lock format now matches what Dependabot writes.** Dependabot
    regenerated with a modern Poetry and produced `lock-version 2.1`, while local
    tooling wrote `2.0` — so its pull requests flipped the file between two
    formats, which is precisely the churn that produced a conflict nobody could
    resolve correctly. Both sides now write `2.1`.
  - **`SOURCE_DATE_EPOCH` is honoured**, which 1.8.2 silently ignored.

  **This requires Poetry ≥ 2.2 locally.** If Poetry came from a distribution
  package, `poetry self update` will fail with a permission error — it cannot
  write into a system-managed directory, and forcing it with `sudo` would fight
  the package manager. Install it user-scope instead, which shadows the system
  copy without removing it:

  ```console
  $ pipx install "poetry==2.4.2"
  ```

  The `build-system` floor moves with it, from `poetry-core>=1.0.0` to
  `>=2.0,<3.0`. That is not cosmetic: anyone building from the sdist resolves
  poetry-core by that constraint, and 1.x emits Metadata 2.1 without
  `License-File`, ignores `SOURCE_DATE_EPOCH`, and would therefore produce a
  different artefact from the one CI verifies as reproducible. Verified by
  installing the built sdist and wheel into clean virtual environments:
  Metadata 2.4, `License: Apache-2.0`, `License-File: LICENSE`, and the CLI runs.

- **Supply-chain and workflow hardening: four additions, each closing a distinct
  gap.**

  **`zizmor`** analyses the workflows themselves. Pinning every action to a SHA
  stops a mutable tag being repointed at malicious code; it does nothing about
  what our own workflows do with untrusted input — template injection into a
  `run:` block, an over-broad token, a `pull_request_target` checking out fork
  code. None of those involve a third-party action at all.

  **`actionlint`**, as a pre-commit hook, covers correctness where zizmor covers
  security: unknown contexts, malformed matrices, expression type errors.
  Verified discriminating — an undefined context is reported with an exact line
  and column.

  **`osv-scanner`** gates both CI and the release. Not redundant with Dependabot,
  for a structural reason rather than a data one: Dependabot alerts are an
  asynchronous platform service, not a workflow step, so they cannot block
  anything. The release-time scan catches an advisory published between the merge
  and the tag. `pip-audit` was rejected because it cannot read `poetry.lock` —
  upstream closed that as not planned — so it would scan an exported file rather
  than the lock that ships.

  **The SBOM is now attested.** A plain attached file has no cryptographic
  binding to the run that produced it and can be swapped; this binds it to the
  workflow identity using the same Sigstore model the distributions already rely
  on through PEP 740.

- **Build reproducibility is now verified in CI** — two builds of the same commit
  must produce identical bytes.

  `SOURCE_DATE_EPOCH` is derived from the analysed commit, the same convention
  the `--deterministic` report flag uses, so a build and a report cut from one
  commit agree on what "now" means. It is set because it is *measurably*
  honoured on the pinned Poetry 2.4.2 — wheel entry timestamps track the value
  exactly. On the previously pinned 1.8.2 it was inert, pinning entries to
  `(1980, 1, 1)` regardless, and setting it there would have looked meaningful
  while doing nothing.

  The job still builds twice and compares rather than trusting the mechanism.
  Poetry falls back to a fixed date when the variable is absent, so a build can
  be reproducible for the wrong reason; only comparing two builds shows whether
  the property actually holds.

- **`RELEASE.md`** — the release procedure, which existed only in gitignored notes.
  A project with a PyPI Trusted Publisher and PEP 740 attestations had no written
  release process in the repository at all: the tag ceremony, what the publish
  workflow does, how to verify from the published artefact rather than the source
  tree, and how to recover a bad release (yank and re-publish; never delete — a
  filename can never be reused). It also names the three repository settings the
  release path depends on, which live on GitHub and are easy to lose.

- **Architectural fitness functions** — `tests/unit/test_architecture.py`. Tests
  whose subject is a *structural property* rather than a behaviour, so the build
  fails when the shape stops holding rather than when a feature breaks. The term
  is from Ford, Parsons and Kua, *Building Evolutionary Architectures* (2017),
  and `docs/ARCHITECTURE.md` now names it alongside the other lineage this design
  borrows.

  Nine properties, each written against the AST rather than a text search — a
  structural check built on `grep` matches comments and docstrings, so it can
  pass while the property it names is false. The offline guarantee stated
  structurally (nothing capable of opening a socket is imported anywhere, which
  is a stronger claim than "this run made no request"); no dynamic import or
  subprocess, which would be a way back out to the network the import check
  cannot see; the direction of first-party imports, resolved through relative
  imports as well as absolute ones; the read-only guarantee (only the renderer
  and `init` may write to disk, including through `Path.open` and GitPython's
  dynamic command dispatch); the exit-code contract (no literal code, so a
  fourth cannot widen a published contract unnoticed); that the exit-code enum
  defines exactly the three published codes; and completeness of the
  configuration surface.

  Ruff's `mccabe` complexity limit is now stated explicitly rather than inherited
  from the tool's default. It was already active and caught three genuine cases
  during this release, each resolved by extracting a function rather than raising
  the ceiling.

- **A Lorenz curve and Gini coefficient, replacing an ad-hoc concentration
  number.** The default report now shows how evenly commits are distributed
  across contributors — the cumulative share of commits against the cumulative
  share of contributors, plotted against a diagonal of perfect equality.

  Both are borrowed deliberately. The Lorenz curve (1905) and the Gini
  coefficient (1912) are the standard instruments for concentration in a
  population, and a century of interpretation *and of documented weakness* comes
  with them. What they replace — "how many contributors account for a majority of
  commits" — had no literature behind it, no defined range, and a step change in
  value whenever one contributor crossed half.

  Crucially, neither names anybody, and the curve is unchanged by who sits where
  in it. It answers a question about the repository, which is why it stays in the
  default report while the per-person ranking does not.

  The report states the limits beside the chart: a high value is not a fault and
  a low one is not a target, a single-maintainer project scores 0 by definition,
  and the maximum for a sample of *n* contributors is `(n-1)/n`, so the number is
  comparable against this repository over time and not against a different one.

- **A Contributor Licence Agreement, and a `PRIVACY.md`.** Contributions are now
  accepted under [`CLA.md`](CLA.md) version 1.0, alongside a Developer Certificate
  of Origin sign-off. The CLA grants the rights, including the ability to offer
  the project under an additional licence later; the DCO certifies provenance per
  commit. Recorded as [ADR 0009](docs/adr/0009-contributor-licence-agreement.md),
  which also narrows the claim in ADR 0007 that Apache-2.0 §5 left nothing to
  administer — §5 carves out "any separate license agreement you may have
  executed with Licensor", which is what this is.

  The text is adapted from the Apache ICLA v2.2 under the ASF's express reuse
  permission, with all Apache references removed and the derivation noted as that
  permission requires, plus the outbound-licence clause from the Harmony
  Agreements under CC BY 3.0. It carries a floor the ICLA does not: whatever else
  the project is later licensed under, contributions stay available under the
  licence in force when they were made.

  **Acceptance collects nothing.** A contributor ticks a box in the pull request
  and signs off their commits — both data they publish themselves — and a CI job
  verifies it and writes nothing. There is no signatures file, no database, and
  no third-party service, which is deliberate: a signature register would make
  the maintainer a data controller for a set of names and addresses, and a
  committed one could never be erased from anybody's clone.

  `PRIVACY.md` states what the tool does with data (nothing leaves your machine),
  what the *report* contains (contributor names and email addresses, which makes
  whoever circulates it responsible for it), and what the project holds about
  contributors.

- **`reveille capabilities`** — a description of what the tool can and cannot do,
  in plain text or JSON. Written for a program as much as a person: an agent or a
  script can ask the installed binary directly instead of inferring from a README.

  The document is deliberately split. The version, the output schema version, the
  commands with their options and the exit-code contract are **read from the
  running program**, so they cannot drift from it — this project has already
  shipped a README documenting a subcommand that never existed, and a
  machine-readable description written by hand would rot the same way. What
  cannot be derived — what the tool is *for*, what it refuses to claim, and the
  caveats that change how a number should be read — is stated once and tested for
  completeness.

  The `cannot` list is the load-bearing half. It says in machine-readable form
  that Reveille does not measure productivity, performance, contribution value or
  code quality; that it is not fit for performance review, compensation,
  promotion, redundancy or hiring decisions; that commit concentration is not a
  bus factor; that it reads no source code, only commit metadata; and that
  cross-repository per-person aggregation was cut deliberately rather than left
  undone. A tool that advertises only its strengths is one an agent will misuse.

- **The JSON output now records its own provenance.** A report stated numbers without
  stating what produced them, so two reports that disagreed could not be reconciled.
  JSON output now carries a `provenance` block: the Reveille version, the analysed
  HEAD commit SHA, whether a `.mailmap` was applied, whether ranking was enabled and
  under which weights, and the filters **as requested** — `requested_branch`,
  `requested_since`, `requested_until`, `exclude_authors`, `min_commits`. The
  distinction matters: `analysis_since` records where the window began, while
  `requested_since` records whether anyone asked for it, and without both a reader
  cannot tell "the full history, which starts in March" from "filtered to start in
  March". Ranking weights are `null` when ranking is off, because reporting weights
  that were never applied would be a false statement.

- **`schema_version`, as the first key in the JSON document**, so a consumer can
  decide whether it can parse the rest before trying. It starts at `1.0` and is
  independent of the release version. v0.7.0 renamed `derived.bus_factor` to
  `derived.commit_concentration` and a pipeline reading the old key got a `KeyError`
  with no way to tell which shape it had been handed; this is the last output change
  that will be undetectable.

- **`--deterministic`, producing byte-reproducible output.** Verified for both HTML
  and JSON: two runs over an identical repository produce identical bytes. It pins
  `generated_at` to the analysed HEAD commit's timestamp, the way a reproducible
  build pins to `SOURCE_DATE_EPOCH`, and closes the analysis window on the last
  commit rather than on `date.today()` — otherwise the ranking's recency component
  still varies with the clock. **It therefore changes scores, not merely bytes**,
  which is why it is opt-in and why provenance records that it was used.

- **`make check-lock-sync`**, asserting `poetry.lock` still agrees with
  `pyproject.toml`, wired into CI. This is what audit finding #20 actually asked for.
  `make check-lock` answers a different question — whether the file parses at all —
  and a lock can be perfectly valid TOML while describing a dependency set nobody
  asked for.

- **`poetry.lock` can no longer be merged textually.** `.gitattributes` marks it
  `-merge`, so Git keeps the current branch's version and declares a conflict instead
  of writing conflict markers into a generated file. "Keep both sides" is never a
  valid resolution for a lock file, but it is the natural gesture in a conflict
  editor; removing the markers removes the gesture. Verified by replaying the original
  merge: the conflict is still raised, no markers are written, and the retained file
  still parses.

- **`make check-lock`, and a CI job that runs before anything installs.** The
  `lockfile` job validates the lock using only the standard library, and `lint`,
  `typecheck` and `test` all depend on it. The gate deliberately avoids Poetry: an
  unreadable lock is exactly what stops Poetry running, so a check that needed it
  could never report the failure it exists to catch. The release SBOM job validates
  the lock too, since `SECURITY.md` promises the SBOM is byte-reproducible from it.

- **`make check-licence`**, asserting `LICENSE`, `pyproject.toml` and
  `reveille.__licence__` agree. There was previously no guard on `__licence__` at all.

- **Every source file carries a two-line SPDX header**, including the report template,
  so a file still declares its licence and copyright holder if it is ever separated
  from this repository.

- **Workflow hardening**: `persist-credentials: false` on all eight `actions/checkout`
  steps, `timeout-minutes` on every job (GitHub's default is 360), and concurrency
  groups on `ci.yml` and `codeql.yml` — deliberately not on `publish.yml`, where
  cancelling a half-finished publish is worse than letting two run.

- **Dependency updates are grouped into one pull request per ecosystem.** Ungrouped,
  26 dependency PRs merged between v0.7.0 and this release, and every merge was an
  opportunity to hand-resolve a `poetry.lock` conflict — which is what broke `main`.

- **`.github/PULL_REQUEST_TEMPLATE.md`**, whose "Verified" section asks what was run
  and what it showed, and reminds the author to break any new guard and watch it fail.

- **403 new tests, taking the suite from 355 to 758.** Twenty-one new files
  carry 401 of them: fifty-four on the chart palette, which recompute OKLab
  distance, dichromat simulation and WCAG contrast on every run rather than
  trusting a comment; thirty-one security regression tests; twenty-nine on
  file-level analysis and twenty-nine on the repository profile; twenty-six
  each on the Lorenz curve and the capability document; twenty-five on
  per-path churn; twenty-three each on provenance and on the ranking default
  across all three output formats; twenty-two on the change-size histogram;
  twenty on the generated findings; fourteen each on commit concentration and
  chart colour assignment; twelve on report theming; nine each on
  architectural fitness functions, the CLA gate and chart label collisions;
  eight each on the report's inline JavaScript, executed under Node, and on
  this repository's own `.mailmap`; six on licence declarations; and four on
  lock integrity. The remaining two extend existing files.

  Each was observed failing against the defect it guards before being trusted.
  Several were written *because* a mutation survived: the first Lorenz tests
  passed with the chart deleted from the report, and the first repository
  profile tests passed with the radar's polygon left open, because the fixture
  used the same value on every axis.
### Changed

- **The contributor ranking is off by default.** `--ranking` turns it on;
  `--no-ranking` still works, so no existing invocation breaks. This is a
  **breaking change to default output in every format**, and it is the intended
  cost — the previous default was the problem.

  Every release since 0.6.0 added a caveat around this feature rather than
  changing it: that the weights are a judgement not a derived model, that it
  measures volume and regularity of commits rather than contribution or value,
  that DORA and SPACE both say such measures must not be applied to individuals.
  All true, and none of it changed what a person saw when they ran the command —
  a report opening with named individuals ranked by score and labelled with a
  military rank. Documentation does not travel with the artefact, and the HTML
  report is designed to be forwarded. Recorded as
  [ADR 0010](docs/adr/0010-ranking-is-opt-in.md).

  When ranking is off, `tier`, `tier_designation`, `composite_score` and
  `percentile` are **absent** from the JSON rather than present with sentinel
  values. `"tier": 0` is a number a consumer can mistake for data; an absent key
  cannot be. `provenance.ranking.enabled` says which shape to expect.

- **The licence moves from MIT to Apache-2.0.** Versions up to and including 0.7.0
  remain MIT permanently — relicensing is prospective only, and those versions stay
  available under MIT from the Git history. Apache-2.0 adds three things MIT does not:
  an express patent grant (§3), an automatic inbound-equals-outbound rule for
  contributions (§5) so a pull request needs no contributor licence agreement, and an
  explicit trademark non-grant (§6). The cost is real but narrow: §4(b) requires
  modified files to carry change notices, and Apache-2.0 is incompatible with GPLv2
  (though compatible with GPLv3). Checked first: all 25 runtime packages are
  permissive, with zero copyleft and no GPL-2.0-only dependency. Recorded as
  [ADR 0007](docs/adr/0007-apache-2-0-licence.md). No `NOTICE` file is created —
  §4(d) binds downstream only if one exists, and Reveille vendors nothing that needs
  attributing.

- **`metadata.default_branch` is renamed to `metadata.analysed_branch`, and now holds
  the right value.** This is a **breaking JSON key change**. The old field held
  neither the default branch nor the analysed one: it was recomputed from whatever was
  checked out, ignoring `--branch`. A report generated with `--branch main` from a
  feature checkout named the feature branch, in the JSON and in the HTML, which renders
  it as "Branch:". On `main` all three meanings coincide, which is why it survived to
  v0.7.0. Accepted pre-1.0 on the same reasoning as
  [ADR 0005](docs/adr/0005-commit-concentration-not-bus-factor.md). Recorded as
  [ADR 0008](docs/adr/0008-output-provenance-and-schema-version.md).

### Fixed

- **The Contribution Breakdown now uses one form per question.** It carried
  four charts in two pairs, each pair encoding the same vector twice: a bar and
  a donut of commits, a bar and a donut of lines. Removing both donuts went too
  far in the other direction — part-of-whole is the one job a pie does well,
  and "is this one person's repository" is read off a single wedge. **Share of
  Commits is a donut**, with exact counts in the table above so the pie is not
  asked to do the comparison a bar does better. **Lines Changed stays a grouped
  bar**, because added against deleted is two series and a pie cannot show it
  at all. The commits bar and the lines-share donut are gone, along with their
  builders — a builder nothing renders is dead code, and a test now fails if
  one is left unwired.

- **The change-size histogram did not read as a distribution.** Its bins widen
  by roughly 4× at each step, so a bar's height is a count over a wider range
  rather than a density, and the tallest bar need not contain the typical
  commit. The median is now marked on the bucket it falls in, which is what
  turns a row of bars into a shape a reader can describe. The caption says the
  bins widen and why linear bins would not work.

- **The report was reorganised around what a reader looks for first.** The
  findings block sat fourth, behind two charts and a radar, while
  `docs/PLAYBOOK.md` promised "findings first, evidence after". It is now
  first, followed by the distribution — the question with the highest stakes —
  and then the evidence. Section headings were **10px uppercase**, which made
  the document's structural landmarks its smallest text, about 7.5pt in print;
  they are now 17px sentence case, since uppercase removes the word-shape cues
  a reader scans by.

- **A dark-themed report printed as a near-blank page.** The theme persists in
  `localStorage`, and browsers print text colour but not background colour by
  default, so a reader who had ever pressed "Dark Mode" printed `#e6edf3` on
  white paper: **1.18:1**. Printing now forces the light palette, and hides
  controls that cannot be operated on paper.

- **Muted text failed AA on the third surface, and the guard could not see
  it.** `--color-text-muted` on `--color-surface-raised` measured **4.08:1** in
  dark mode — the title of every chart, every finding's evidence figure, every
  empty state. The contrast guard listed two of the three surface tokens the
  template declares; in the light theme the third is identical to the first, so
  nothing looked wrong. Raising the token then tripped a *different* existing
  guard, which asserts muted text stays below secondary: the first fix
  flattened the hierarchy it was meant to preserve. Settled at `#868f99`.

- **The radar drew a white disc on the dark card.** `polar.bgcolor` defaults to
  `#fff` and falls back to `paper_bgcolor`, never `plot_bgcolor` — and since
  the default is fully opaque, the fallback never fires. Two guards passed over
  it: the builder emits no colour, and the theme manager had no `polar` key.
  The defect lived in the gap between them.

- **One fact, two numbers.** The summary card said "Max Inactive Days 13" and
  the findings said "longest quiet run of 14 days". The card counted inactive
  calendar days; the finding counted the gap between active days, which is
  inactive plus one — a structural off-by-one that differed by exactly one on
  every repository. Both now report inactive days.

- **The Gini was shown against a scale that is false for its own sample.** The
  report said "Gini runs 0 (even) to 1 (concentrated)". For two contributors
  the attainable maximum is 0.50, so 0.23 is 46% of the achievable range, not
  23%. The stated ceiling is now the real one.

- **Two summary cards carried a bare number with no unit.** "Commit
  Concentration 1" and "Max Inactive Days 13" now read "Hold Half the Commits"
  and "Longest Quiet Run (days)".

- **The default report named an individual and called them "Top Contributor".**
  Found by a legal review of the artefact, not of the documentation. The fifth
  summary card was never gated on `provenance.ranking_enabled`: `--no-ranking`
  removed the rank column, the designation and the score, and then printed a
  named person under a superlative at the top of the page — the visible first
  name, and the full name to assistive technology. ADR 0010 says the default
  report describes the repository and names nobody, and this card was the one
  place it did not. The slot now carries the Gini coefficient instead, which
  is a repository-level figure and the one the distribution section is built
  on.

- **Screen-reader users were told the table was a ranking in both modes.** The
  visible heading switched correctly between "Contributor Rankings" and
  "Contributors"; the table's visually-hidden `<caption>` said "Contributor
  rankings" unconditionally. One class of reader was told the opposite of
  another.

- **Every report was subtitled "Repository Performance Report".** The project
  spends its documentation declining to call this a performance measure, and
  then asserted it in the artefact, in the line directly under the repository
  name. It now reads "Repository History Report".

- **The generated findings described a working pattern in teams too small to
  hide anyone.** Omitting a name does not make a sentence non-personal: GDPR
  Recital 26 asks whether a person can be *singled out* by any means
  reasonably likely to be used, and in a two-person repository "31% of commits
  were authored at a weekend" identifies somebody at zero cost — to their own
  colleague, and to anyone the report is forwarded to, with the contributor
  table four sections below completing it. Behavioural findings are now
  withheld below three contributors: the weekend finding entirely, and the
  leading-share clause of the distribution finding, which keeps the Gini.
  Volume and recency describe the repository at any size and are unchanged.

- **Two contributors sharing a display name collapsed into one, differently in
  each chart.** ADR 0002 makes the lowercased email the identity key, but the
  charts labelled by display name, which is not unique. Plotly then resolves a
  repeated category label differently per trace type: a bar chart collapses
  the bars onto one category, a pie sums the slices, a line chart draws two
  legend entries a reader cannot tell apart. Measured against this repository
  before its `.mailmap` existed — 201 commits under one address and 1 under
  another — the table said 201 and 1, the bar chart said 201, and the pie said
  202.

  A `.mailmap` fixes the case of one person under two addresses. It is the
  wrong tool for two genuinely different people who share a name, and most
  repositories have no `.mailmap` at all, so the charts are now correct
  without one: a name occurring once is drawn as it is, and a name occurring
  more than once carries the address that distinguishes it. The map is built
  over every contributor rather than the subset a given chart draws, so one
  identity keeps one label across the legend, the bars, the pies and the
  heatmap menu.

- **The ranking opt-in was real only in JSON; the two formats people read still
  ranked them.** `--ranking` defaults off in this release, but the HTML template
  and the CSV writer both gated on `ranked_contributors` being non-empty — and
  that list is populated with placeholder rows either way, so it was never the
  gate. The default report therefore still opened a section headed **"Contributor
  Rankings"**, printed a rank number against every named individual, and carried a
  screen-reader caption stating the rows were "ordered by composite score" when
  every score was `0.0` and the real ordering was by commit count. The CSV — the
  format most likely to be opened in a spreadsheet and sorted — still emitted
  `tier`, `composite_score` and `percentile` as zeroes, one function below the
  JSON writer that omits them on purpose and explains why in a comment.

  All three formats now branch on `provenance.ranking_enabled`. With the ranking
  off the table is headed "Contributors", loses its rank, designation and score
  columns, and says it is ordered by commit count; the CSV omits the same four
  fields JSON omits. The underlying figures are untouched — opting out of the
  ranking does not cost anyone their commit counts. `tests/unit/adapters/
  test_ranking_presentation.py` asserts this across all three formats in both
  directions.

- **`reveille init` scaffolded the opposite of the new default.** The generated
  `reveille.toml` said *"Set to false to omit the contributor ranking table"* over
  a commented `enabled = true` — pre-0.8.0 semantics, written into the one file
  the tool creates in a user's repository. A user uncommenting the line as shown
  would have turned the ranking **on** believing they were accepting a default.
  The scaffold now shows `enabled = false`, states that uncommenting turns it on,
  and points at the caveat.

- **Three pairs of series colours were indistinguishable in normal vision.**
  The eight-slot palette was replaced in this release with a "measured" one,
  and it had not been measured against every pair. Recomputing all 28 pairs in
  OKLab found 13 below target — and not only for colour-blind readers: orange
  against red measured 7.1 in ordinary vision, magenta against red 7.8, blue
  against violet 9.8. Two contributors drawn in colours nobody can separate is
  a chart stating something false.

  A series colour here has to clear three constraints at once, because one
  fixed set is drawn on both themes: 3:1 against each plot surface, 15 OKLab
  units from every other slot in normal vision, and 6 units under simulated
  protanopia, deuteranopia and tritanopia. Searched over 29 candidates, **the
  largest set satisfying all three is four.** The palette is now those four —
  Okabe & Ito's Color Universal Design hues where they clear the dual-surface
  requirement — and both `_MAX_SERIES` and `_PIE_MAX_SLICES` derive from its
  length, so a fifth contributor aggregates rather than borrowing a hue.

  `tests/unit/adapters/test_palette.py` carries the arithmetic and recomputes
  all of it on every run, including two tests that check the colour-blindness
  simulation still narrows a known red/green pair — a CVD check that cannot
  see a confusable pair proves nothing. It immediately found a second defect:
  the neutral used for the residual pie slice and the Lorenz reference line
  now sat close to three of the new hues, so the aggregate would have read as
  a person. It is a true neutral of zero chroma, which is the property that
  actually separates scaffolding from identity.

- **Axis titles were drawn over the tick labels, and contributor names were
  cut off.** Every chart used a fixed 50px bottom and 60px left margin. That
  is a guess, and it was wrong in both directions: the weekly timeline's
  `-45°` date labels ran under the word "Week", and the contributor bar chart
  truncated names to `dabot[bot]` and `Chilakanti`. Both axes now set
  `automargin`, so Plotly measures what it has drawn and reserves the space
  it needs.

- **The Gini coefficient sat where the legend sits.** It was the Lorenz
  chart's own title, anchored top-left; Plotly anchors the legend there too,
  and the two overlapped in every export. It is now a figure on the section
  heading. The test that held it to the domain calculation was repointed
  rather than dropped, and a new one fails if it is put back inside the plot.

- **The distribution caption was a two-paragraph essay above the chart.** A
  reader looking for the finding had to read past the method to reach it. The
  lead is now one sentence; the caveat — that this describes the repository
  and not the people in it — is a short footnote under the chart, where a
  reader who is questioning the finding will look for it. Printing rules were
  added at the same time, so a chart or table is no longer split across a PDF
  page break.

- **This repository had no `.mailmap`, and its own report showed it.** One
  commit made through the GitHub web interface carried the account's noreply
  address, so the contributors table listed three people where there are two.
  The spare row was the smaller problem: the charts key on the display name,
  and Plotly resolves a repeated label differently per trace type — a bar
  chart collapses the bars onto one category, a pie sums the slices. The
  table read 201 and 1, the bar chart read 201, and the pie read 202. Three
  views of one repository, three answers. A `.mailmap` now maps the
  identities; all three agree at 202, and the User Guide points at the file
  as the worked example of the case that produces it. `git shortlog` and
  GitHub's contributors graph agree too, which needed the prefixed noreply
  address mapped literally — Reveille strips the numeric prefix before
  resolving, and they do not.

- **The User Guide still promised what ADR 0010 refuses.** Its identity
  section said a `.mailmap` ensures "ranking and contribution metrics reflect
  actual individual output". The generated scaffold was corrected earlier in
  this release and the prose it was copied from was not. It now says what
  `.mailmap` does: one person committing under several addresses is counted
  once rather than once per address.

- **The generated `.mailmap` made the claim this release exists to retract.** Its
  header said mappings ensure *"rankings reflect actual individual output"* —
  exactly the reading ADR 0010, `reveille capabilities` and the DORA/SPACE
  citation all refuse. It now says what `.mailmap` actually does: one person
  committing under several addresses is counted once.

- **The CLA check could never pass with the pull-request template this repository
  ships.** The acceptance pattern required the tick and the `Reveille-CLA-1.0`
  token on the same physical line, while the template wraps that bullet across
  three. Every external contribution would have failed the gate, and the failure
  message told the contributor to tick a box they had already ticked. The check
  now scopes to a single markdown list item — the ticked line plus its indented
  continuations — so it accepts the wrapped form while still rejecting a ticked
  "I ran the tests" box that merely has the token somewhere else in the body.
  `tests/unit/test_cla_gate.py` runs the shipped script against the shipped
  template, so the two cannot drift apart again.

- **`GitReader.unmatched_exclusions` never cleared.** It was assigned only when
  non-empty, so a reader reused for a second call still reported the first call's
  failed `--exclude-author` filter — a warning about a filter the caller had not
  asked for. It is now cleared on entry and assigned unconditionally.

- **`actionlint` was configured but never enforced.** It ran as a pre-commit hook,
  and `make precommit` was referenced by no workflow, so the cited
  workflow-correctness guard only ever ran for developers who had installed the
  git hooks locally. CI now runs it as a `Workflow correctness` job.

- **The workflow-pin guard globbed `*.yml` only.** A `.yaml` workflow — which
  GitHub honours identically — would have been entirely unchecked for SHA pinning,
  and the discovery test counts pins rather than files, so it would not have
  noticed. Verified by dropping an unpinned action into a `.yaml` file and
  watching the guard fail.

- **Pre-commit hooks were pinned to mutable tags** while `test_workflow_pins.py`
  requires SHA pins for GitHub Actions on the grounds that a movable tag is an
  arbitrary-code seam. A pre-commit hook executes on every developer commit and is
  the same seam, so both third-party hooks are now pinned by commit.

- **A screen-reader accessibility test asserted a magic number.** It required at
  least ten `scope="col"` attributes — the ranked table's column count — so
  removing three columns for the ranking opt-in failed it with nothing wrong. It
  now asserts the property it was proxying for: that no column header lacks a
  scope, whichever columns are present.

- **The offline-guarantee test named three tags, and the guarantee has more than
  three ways to lose.** It rejected a remote `<link href>`, `<script src>` and
  `<img src>`. An `<iframe src>`, an `<object data>`, a `<video poster>`, a CSS
  `@import` and a CSS `url()` each forfeit the offline guarantee, and all five
  were confirmed to pass that test with the violation present. The property is
  now asserted instead: nothing the browser fetches — in markup or in the inline
  stylesheet — may name a remote host. `<script>` bodies stay excluded, because
  the vendored Plotly bundle carries map-tile attribution URLs as string
  literals for trace types Reveille never emits; `<style>` bodies are not
  excluded, because a stylesheet is applied. `<a href>` is deliberately still
  allowed: it navigates on a click and loads nothing, and flagging it would make
  the guard cry wolf. All seven violations were observed failing the new test,
  and a remote `<a href>` was confirmed not to trip it.

- **Chart area fills were hardcoded `rgba(...)` literals** that happened to equal
  `_CATEGORICAL_PALETTE[0]`. Nothing coupled them, and the palette was replaced
  wholesale in this release — a further change would have left a fill in the old
  hue beneath a line in the new one. Both now derive from the palette entry.

- **`llms.txt` reintroduced an overclaim** that `capabilities.py` had been
  corrected to remove: *"The only file written is the output path you name."*
  `reveille init` writes `reveille.toml` and `.mailmap`. Same machine audience,
  same correction.

- **The Lorenz curve — the chart that replaces the ranking in the default report —
  shipped with no test at all.** Mutation testing confirmed it could be deleted
  from the report entirely, have its Gini figure doubled, or fill the wrong region,
  with the whole suite still passing; the ranking it replaces has thirty-odd tests.
  `tests/unit/adapters/test_lorenz_chart.py` adds twenty-five, covering geometry,
  the Gini title, colour coupling, degenerate inputs, and — the mutation the first
  draft of those tests missed — that the chart actually reaches the rendered report.

- **`poetry.lock` was not valid TOML, and CI failed on seven consecutive merges to
  `main`.** A merge conflict inside plotly's `[package.extras]` table was resolved by
  removing the conflict markers and keeping both sides, which duplicated four keys
  (`dev`, `dev-build`, `dev-core`, `dev-optional`). Duplicate keys are a TOML syntax
  error, so `poetry install` failed outright and every `lint`, `typecheck` and `test`
  job stopped before running anything — reporting "Unable to read the lock file",
  which names the symptom rather than the cause. The lock was regenerated: every
  runtime dependency resolves to exactly the version it did before, and six
  development tools moved — `coverage` and `python-discovery` by a minor release,
  `filelock`, `platformdirs`, `ruff` and `virtualenv` by a patch.

- **The chart palette was rebuilt around measurement.** The pre-0.8.0 set put
  `#22c55e` next to `#14b8a6` at a normal-vision perceptual distance of ΔE 11.3 —
  below the 15 floor at which two adjacent series stop being reliably separable —
  and they were adjacent, so the second- and third-ranked contributors were the
  pair that collided. One palette now serves both themes, so no colour changes
  when the theme is toggled. What it was replaced *with* is described under
  **Fixed**: the first replacement was itself measured pairwise only after the
  fact, and four colours is where the constraints actually land.

- **The activity heatmap read backwards in dark mode.** Its colour ramp was fixed
  across themes and ended at a near-black blue: 9.73:1 against the light plot
  background but **1.67:1 against the dark one**. The busiest days faded into the
  background while the quietest glowed — the encoding inverted exactly where the
  data mattered most. There are now two single-hue ramps, one per theme, each
  checked so contrast against its own surface rises at every step. The theme toggle
  re-renders the heatmap rather than relayouting it, because a colorscale lives on
  the trace and `Plotly.relayout` does not touch it.

- **Two charts could draw two different contributors identically.** The
  contributor timeline drew one trace per contributor with `palette[i % len]`, so
  the ninth contributor silently reused the first one's colour and line style; it
  now caps at the palette length, and everyone else remains in the rankings table
  and the heatmap's contributor filter, neither of which has a colour budget. The
  commit-share pie aggregated past eight slices but then requested nine colours
  from an eight-colour palette, so "Other Contributors" wrapped around and shared a
  colour with the top-ranked contributor **inside the same chart**; the residual
  slice now takes a reserved neutral, which is also what it means.

- **`make check-version` and `make check-licence` could pass while checking nothing.**
  Both read their two values through `poetry`, and both compared the results without
  first asserting either was non-empty. If `poetry` failed for any reason, both
  variables became empty strings, `"" != ""` was false, and the guard reported
  agreement and exited 0 — with `__licence__` set to anything at all. Both now fail
  closed and refuse to compare two blanks.

- **`--since` silently dropped commits inside the window.** Git's `--since` is
  *greedy*: the walk stops at the first commit older than the boundary and does
  not resume, so anything further down the parent chain is never examined — even
  when it is squarely inside the range. Measured on a three-commit chain dated
  01-15, 01-01, 01-20 with `--since 2024-01-08`: one commit returned, the 01-20
  one silently lost. Rebases, cherry-picks, merged old branches and ordinary clock
  skew all produce that shape. Now uses `--since-as-filter`, probed for support
  since it needs git 2.37.

- **A malformed `[ranking] weights` printed a traceback and exited 1.** Both
  `float()` and the `RankingWeights` model could raise past the handler, so
  weights that were non-numeric or did not sum to one crashed rather than
  reporting. Exit 1 means "ran correctly, negative answer" on the published
  contract, so a CI job would have read a crash as a clean result.

- **A per-contributor chart had no height limit.** 5,000 contributors produced a
  bar chart 220,080 pixels tall, which no browser renders usefully. Capped.

- **`[report] format` in `reveille.toml` was silently ignored.** The CLI assigned
  `output_format` unconditionally, and the flag's default was `"html"` — so the
  default overwrote whatever the config file said. A user automating a JSON export
  via config got HTML, exit 0, no warning. This is the same defect the `min_commits`
  `None` sentinel was introduced to fix; the fix had never been applied here.
  Verified in all three directions: config-only now yields JSON, an explicit flag
  overrides the config, and no config still defaults to HTML.

- **`--since` and `--until` meant different things on different machines.** Git
  parses a bare `YYYY-MM-DD` in the *local* timezone, while every timestamp
  Reveille renders is UTC. Measured with one commit at `2024-06-10T22:00Z` and
  `--since 2024-06-11`: empty under UTC, empty under `America/Los_Angeles`, a full
  report under `Pacific/Auckland` — same repository, same flags, three different
  answers. Window boundaries are now pinned to UTC, which is also what
  `--deterministic` needs in order to mean anything.

- **Three guards passed while checking nothing**, found by re-breaking every
  invariant rather than by reading:

  - `tests/unit/test_architecture.py` exempted every `__init__.py`, which blinded
    the offline guarantee, the dependency-direction rule and the filesystem-write
    rule *simultaneously* — in the one file guaranteed to execute on import.
  - The offline-moat test matched only double-quoted attributes, so
    `<link href='https://…'>` passed. A sibling check three hundred lines away had
    it right.
  - A security assertion was a disjunction already true on its right operand.

- **`reveille capabilities` failed open.** It read the command list with
  `getattr(group, "commands", {})`, so a Click internals change would have emitted
  a valid-looking document claiming the tool has no commands, exit 0, to a program
  that trusts it. It now refuses. Its test compared `set(X) == set(X)` and would
  have passed with both sides empty; it now also checks an independent literal.

- **The README had lost its licence section and grown a duplicate heading.** An
  edit during this release truncated the file at `## Licence`, so the licence
  section disappeared, `## Contributing` appeared twice, and the table of contents
  pointed at a heading that no longer existed. Every individual link still
  resolved, so nothing failed — the document was internally broken in a way only
  its own structure revealed. Repaired, and two guards added: no `##` heading may
  appear twice, and the contents list must match the headings exactly.

- **`deterministic` was a CLI flag with no `reveille.toml` key.** The field existed
  on the configuration model and the documentation describes `reveille.toml` as
  the single configuration surface, but the parser never read it, so
  `[report] deterministic = true` silently did nothing. Found by the new
  configuration-surface fitness function on its first run, not by review — every
  individual piece worked, which is why nothing else noticed.

- **An author name had no length limit, and one field could exhaust memory.**
  Git imposes no bound, and the field is attacker-controlled under this project's
  threat model. Measured: a single commit with a 100,000-character name turned a
  four-commit repository into a 6.5 MB report; a 1,000,000-character name reached
  1.5 GB of resident memory. The name is repeated in the contributor table, two
  bar charts, every tooltip, the heatmap contributor list, and the JSON and CSV,
  so its cost is multiplied several times over. Names are capped at 256
  characters and addresses at the RFC 5321 limit of 320, with the truncation
  marked. The same repository now produces a 4.3 MB report.

- **`--exclude-author` did not remove a person with a `.mailmap`.** It matched
  only the literal value, so excluding somebody's old address dropped the commits
  authored under it and left them in the report under their canonical identity —
  exit 0, no diagnostic. For the one flag whose stated purpose is privacy, that is
  the wrong direction to be approximate in. An exclusion now expands through the
  `.mailmap` to every identity it ties the value to. The one case that cannot be
  resolved is a display *name* that only ever appeared before the mailmap, because
  a two-field mailmap records the old address and never the old name — the
  documentation now says exactly that instead of claiming more.

- **A warning that mattered was only visible with `--verbose`.** An exclusion
  matching nothing is almost always a typo, and silence made it indistinguishable
  from a filter that worked. A stderr handler is now attached on every run at
  WARNING level; `--verbose` still lowers it to DEBUG, and importing Reveille as a
  library still installs no handler at all.

- **An explicit `--config` was treated as untrusted.** The output-path boundary
  added earlier this release could not tell an auto-discovered `reveille.toml`
  from one the user named, so `--config /my/file.toml` was refused and told the
  user their file had been "discovered automatically", which was false. Only
  auto-discovery is untrusted now.

### Security

An adversarial review found five issues, each reproduced against a real
malicious repository before being fixed. The threat model throughout is that
**a victim runs Reveille against a repository somebody else controls** — a
clone, a fork, a pull-request branch. Everything in git history is then
attacker-supplied text, and so is any `reveille.toml` at the repository root,
because the CLI discovers that file automatically from the working directory.

- **Argument injection into `git log`, allowing arbitrary file overwrite.** A
  revision beginning with `-` is parsed by git as an option, and the trailing
  `--` separates revisions from *paths* — it does not protect the revision
  slot. `--branch "--output=/path/to/file"` made git write its log output over
  that file. Reachable with no flags at all through an auto-discovered
  `reveille.toml`, so running `reveille generate` inside a clone was enough.
  Revisions beginning with `-` are now refused, and `--end-of-options` is
  passed as a second line of defence.

- **CSV formula injection.** Contributor names are written to a CSV opened with
  a BOM specifically so Excel reads it directly, and nothing neutralised a
  leading `=`, `+`, `-`, `@`, tab or carriage return — the route to `HYPERLINK`
  exfiltration and, historically, DDE command execution. Free-text cells are
  now prefixed with an apostrophe when they would otherwise be evaluated.
  Numeric columns are untouched, so a real minus sign still reads as one.

- **Contributor forgery through separator injection.** The single-pass reader
  splits `git log` output on ASCII 0x1E and 0x1F. Git's ident sanitiser strips
  `<`, `>` and newlines from an author field but **not** other control
  characters, so a commit object written with `git hash-object --literally`
  could inject a whole extra record and fabricate a contributor — who the
  ranking would then promote into a tier. Records are now accepted only if
  their object name appears in a list `git rev-list` produced, where the
  attacker has no say. Scrubbing the fields afterwards cannot fix this and was
  not enough on its own: by the time a field is scrubbed, the split has already
  happened.

- **Output path validation ran on the wrong path, and writes followed symbolic
  links.** The CLI validated the `--output` flag but wrote the merged value, so
  a path supplied by a configuration file skipped the traversal check
  entirely. Separately, `write_text` follows a symlink, so an output path
  pointing at one overwrote its target. Both are fixed; the symlink check runs
  before the path is resolved, because `Path.resolve()` follows the link and
  makes the check pass every time.

- **A forged timestamp crashed the run.** A commit carrying a non-numeric or
  out-of-range `%ct` raised an unhandled `OverflowError`. That record is now
  skipped and the report still generates.

**Verified unaffected**, and worth stating because they were tested rather than
assumed: HTML and JavaScript injection into the report (Jinja2 autoescaping is
on and chart JSON is escaped at the `</` sequence, so payloads stay inert
text); the offline guarantee (zero remote-loading tags; the only network code
in the vendored Plotly bundle is map-tile handling that is unreachable because
no map trace is ever constructed); the `.mailmap` parser (all patterns linear,
no ReDoS); and the CI workflows (no `pull_request_target`, no untrusted
interpolation into `run:` steps).

- **A second adversarial review found three more, plus five smaller issues.**
  The first pass had fixed a symlink check that ran on the **final path
  component only** — and a symlinked *parent directory* is not a symlink at the
  leaf, so the guard passed while a 4 MB report landed outside the repository.
  Git stores symlinks, so a hostile repository can commit one; the victim clones
  and runs bare `reveille generate`, and an auto-discovered `reveille.toml`
  chooses the destination. An output path supplied by a configuration file is now
  a hard error if it resolves outside the repository. An explicit `--output` is
  unaffected, because a path the user typed may legitimately point anywhere.

- **`reveille init` had no symlink guard at all**, and `.mailmap` is a Git-native
  file a repository can commit *as a symlink*. A dangling link also passed the
  `exists()` check, so no `--force` was needed. Both writers now refuse.

- **A configuration reading `enabled = "false"` switched the ranking ON.** The
  parser used `bool(...)`, and every non-empty string is truthy. Given that the
  ranking is the one feature that names individuals, that was the wrong direction
  to fail in. Non-boolean values are now rejected outright.

- **`--exclude-author` republished the excluded person's address.** The one
  operation whose purpose is to keep somebody out of the report wrote their email
  into a labelled `provenance.filters.exclude_authors` field — promoting it from
  one row among many to something greppable. Provenance now records
  `exclude_authors_count`, which still distinguishes a filtered report from an
  unfiltered one without republishing anybody.

- **`--exclude-author <name>` silently missed anyone renamed by a `.mailmap`.**
  `git log --format=%an` shows the *pre*-mailmap name, so that is what a user
  copies — and only the resolved name was matched. The person stayed in the
  report, fully identified, exit code 0, no diagnostic. Both raw and resolved
  identities are matched now, and a filter that matches nothing is reported
  rather than passing in silence.

- **A malformed `reveille.toml` printed a traceback and exited 1.** `int()` and
  `list()` were called bare, so a mistyped value raised outside the handler.
  Exit 1 means "ran correctly, negative answer" on this project's published
  contract; a CI job branching on it would read a crash as a clean result. Each
  parser now raises a typed error naming the offending key, and exits 2.

- **The capability document overstated two guarantees.** It claimed the analysed
  repository is never modified and that the only file written is the report you
  name — both false for `reveille init`. Corrected, because the whole point of
  that document is that a program can trust it.

- **The CLA acceptance check matched a tick on an unrelated line.** The pattern
  was unanchored with `re.DOTALL`, so any ticked box followed anywhere by the
  agreement string counted — including one inside a code fence. It is now scoped
  to a single markdown list item. The first attempt anchored to a single physical
  line, which could never match the wrapped template this repository ships; see
  *Fixed*, above.

- **31 security regression tests.** Each was observed failing against the
  reintroduced vulnerability. One of them did not, on first writing: the
  forgery payload was rejected by an unrelated field-count check rather than by
  the guard under test, so it proved nothing. It was rebuilt until removing the
  guard genuinely failed it.

## [0.7.0] — 2026-08-06

### Added

- **The ranking weights are now justified rather than merely stated.** The defaults
  (30/25/25/20) appeared in the README, the User Guide, and two docstrings with no
  recorded reasoning anywhere in the codebase — the one part of Reveille most likely to be
  questioned was the one part that could not answer. They are now documented as a
  judgement rather than a derived model, with the reasoning for their relative ordering:
  commits weighted highest for robustness, lines lower because a lockfile or reformatting
  pass distorts them, recency lowest because recency is a property of the analysis window
  rather than of the person.

- **Documentation of what the ranking does not measure.** The README, the User Guide, and
  `domain/ranking.py` now state plainly that the ranking measures volume and regularity of
  commits — not contribution, productivity, or value — and that it must not be used to
  assess individuals, which is the explicit position of both DORA and SPACE. The military
  tier designations are described as a visual device, not a rank, and `--no-ranking` is
  documented as the way to drop scores while keeping every other section of the report.

- **`llms.txt`** — a short index pointing a coding assistant at the right document, plus
  the handful of facts about Reveille that are easy to get wrong: that it never writes to
  a repository, that merge commits are excluded so its counts are lower than `git log`,
  that commit concentration is not a bus factor, and that the ranking must not be used to
  assess individuals. It is a proposed convention, not a standard, and nothing depends
  on it.

- **The link test now checks absolute self-referential URLs.** The README and `llms.txt`
  link to their own repository by full URL so they render correctly on PyPI, which the
  relative-path check could not see; 17 such links are now verified to point at files that
  exist.

- **`docs/ARCHITECTURE.md` documents how Reveille is built.** The architecture record
  previously existed only in a gitignored working file, so a contributor cloning the
  repository could not read the layering contract they were expected to honour. It covers
  the dependency rule and framework ownership, the domain model, the error model and exit
  codes, the analysis pipeline, identity resolution, ranking, and the invariants the test
  suite exists to protect. It was rewritten against the source rather than copied: the
  prior record was pinned at v0.5.0 and predated the exception rename, JSON and CSV
  export, `ProgressEvent`, exit codes, the single-pass history read, and the commit
  concentration rename.

- **`docs/adr/` records six decisions with their reasoning** — unconditional merge-commit
  exclusion, email as the identity key, lower-bound percentile ranking, the single-pass
  `--numstat` read, commit concentration over "bus factor", and the offline single-file
  report. Each states what the decision costs and what it rules out, so a future reversal
  argues with the original reasoning rather than reconstructing it.

- **A layering test enforces the dependency rule.** `tests/unit/test_layering.py` imports
  each layer in a clean interpreter and asserts which frameworks reach `sys.modules`. A
  contract that lives only in a document erodes one convenient import at a time with
  nothing failing; this one fails the suite.

- **A documentation link test** asserts that every relative link between repository
  documents resolves, and that no ADR is missing from its index. Cross-references rot
  silently — a renamed file leaves a link that still reads correctly and 404s.

- **`.gitattributes`, `.editorconfig`, `.github/CODEOWNERS`, and `CODE_OF_CONDUCT.md`.**
  The consequential one is `* text=auto eol=lf`: without it, checkouts on different
  platforms produce different bytes for the same commit and cross-platform contributors
  generate whole-file diffs that bury the actual change. No tracked file currently
  contains CRLF, so adding it produces no renormalisation diff. `.editorconfig` is
  deliberately narrow and defers all formatting to ruff rather than restating it.

- **Every tagged release now generates a CycloneDX 1.6 SBOM.** The bill of materials
  covers the runtime dependency graph resolved from `poetry.lock`; development and test
  dependencies are excluded, because they describe how Reveille is built rather than what
  an installation of it contains. It is uploaded as the `sbom` workflow artifact and
  attached to the GitHub Release. Generation runs in a job that is independent of
  publishing in both directions, so a failure to produce an SBOM cannot withhold a
  release. The same file can be regenerated from any checkout with `make sbom`, and the
  output is byte-reproducible for a given lock file, so a regenerated SBOM can be compared
  directly against a published one. The generator is deliberately not a project
  dependency — it reads `pyproject.toml` and `poetry.lock` as files, so the tool that
  describes the dependency graph is not a member of it.

- **`SECURITY.md` now documents how to verify a downloaded distribution.** Reveille has
  been publishing [PEP 740](https://peps.python.org/pep-0740/) attestations since the
  release workflow was written — `pypa/gh-action-pypi-publish` produces them by default
  from v1.11.0 onward, this repository pins v1.14.1, and the required `id-token: write`
  permission was already granted — but nothing said so, and an unstated guarantee is not
  one a consumer can act on. The policy now records the trusted-publisher setup, the exact
  `pypi-attestations verify pypi` invocation, and the caveat that the CLI describes itself
  as experimental even though the attestation format is a standard.

- **A test asserts every GitHub Action is pinned to an immutable commit SHA** and that its
  trailing comment names a precise version. An action referenced by a mutable tag executes
  whatever that tag points at on the day the workflow runs, which is an arbitrary-code
  seam in the release path.

- **Two tests hold the CLI reference to the CLI.** One asserts `reveille version` fails.
  The other compares the commands named in the README's CLI Reference against the commands
  Typer actually registered, in both directions — a documented command that does not
  exist, and a real command the README omits. The commands are read from the Typer group
  rather than parsed out of `--help` text: a first attempt did parse the help output and
  passed while the README documented a nonexistent command, because the name matched
  inside an option's description sentence.

- **The HTML report is now navigable with assistive technology.** It previously carried
  no ARIA attributes, no table header scopes, and no text alternatives, which matters
  because the report is explicitly built for stakeholder distribution — Confluence
  embedding and email — the context in which WCAG 2.1 AA and EN 301 549 are asked about.
  Specifically: every contributor-table column declares `scope="col"` and each rank cell
  is a `scope="row"` header, so a screen reader announces which column a figure belongs
  to; the table carries a caption naming the repository and analysis window; each of the
  seven Plotly charts is exposed as a single labelled image with a described text
  alternative, since SVG conveys nothing to a screen reader, and the alternatives point
  at the contributor table that carries the same figures; the heatmap contributor filter
  and year selector have accessible names, where the filter previously had none at all;
  the year buttons expose their selected state through `aria-pressed`; summary cards
  present the label and value as one phrase rather than two orphaned elements; the report
  body is a `<main>` landmark; and `prefers-reduced-motion` is honoured per WCAG 2.1
  SC 2.3.3.

- The offline guarantee is now asserted in the test suite: no `<link>`, `<script>`, or
  `<img>` in the rendered report may reference a remote host.

- **Exit codes now distinguish a negative answer from an inability to run.** Every
  command returns `0` (success), `1` (Reveille ran and the repository state does not
  satisfy the request — an empty analysis window, or a repository with no commits), or
  `2` (Reveille could not run — invalid flag value, malformed configuration, a path that
  is not a readable Git repository, or an unwritable output location). Previously every
  failure returned `1`, so a CI job could not tell "this repository has nothing to report
  yet", which may be acceptable, from "this step is misconfigured", which is not. The
  codes are documented in the User Guide and are a supported contract. **Anyone currently
  branching on a non-zero exit should note that configuration and repository-access
  failures now return `2` rather than `1`.**

- `--verbose` on `generate` and `validate` writes DEBUG-level diagnostics to stderr: the
  fully resolved configuration after CLI flags and TOML have been merged, the exact
  `git log` invocation, the commit count read, and every file written. Normal output is
  unchanged, so the flag is safe to add to an existing pipeline. Reveille's modules log
  through the standard `logging` module under the `reveille` logger and install only a
  `NullHandler`, so importing Reveille as a library remains silent unless the host
  application configures logging itself.

- Python 3.13 and 3.14 are now supported and tested. The CI matrix runs the full suite on
  3.11, 3.12, 3.13, and 3.14, and both new versions appear in the PyPI classifiers.
  Previously the `^3.11` constraint permitted installation on 3.13 and 3.14 while CI
  tested only 3.11 and 3.12 and the classifiers advertised only those two — users on newer
  interpreters were running an untested, unadvertised configuration. `CONTRIBUTING.md`
  now states the support policy: every non-EOL CPython at or above the 3.11 floor, added
  to the classifiers only once CI proves it, dropped on upstream EOL, and never
  upper-capped below 4.0.

- The CI test matrix sets `fail-fast: false`, so a failure on one interpreter no longer
  cancels the others.

- Complete `.mailmap` support. All four forms documented in gitmailmap(5) are
  now parsed, where previously two were. The four-field form
  (`Proper Name <proper@email> Commit Name <commit@email>`) matches on commit
  name and email together, which is the only form that can disentangle several
  people who committed under one shared address — a default `git config` left
  in place on a build machine, for example. Where more than one entry could
  apply, the most specific wins, matching Git. A comment now runs to the end of
  the line rather than requiring its own line, and names and addresses are
  matched case-insensitively, both as Git does. Verified against
  `git log --use-mailmap`: identical resolved identities across every form.

- `reveille init --mailmap` documents the two previously undocumented forms
  with worked examples, and no longer states that the four-field form is
  unsupported.

### Changed

- **The User Guide documents the single-pass history read.** The pipeline walkthrough now
  states the measured cost (~0.8 ms per commit, so a 50,000-commit history reads in under
  a minute) and states explicitly that Reveille never writes to the repository — no
  commits, no branches, no configuration changes, no mutating Git command.

- **Two module docstrings predated JSON and CSV export.** `services/report.py` described
  step 7 as rendering HTML, and `adapters/renderer.py` called itself the "HTML report
  renderer". Both now describe the three-format dispatch.

- **`CONTRIBUTING.md` no longer claims the domain layer has no framework imports.** It
  does have one: `domain/ranking.py` imports `RankingWeights` from `config.py`, which is a
  Pydantic model. This is a deliberate trade — the alternative is two definitions of the
  same four weights that can drift — but the document stated the stronger claim, and a
  contributor checking it against the source would have found the document wrong. The rule
  is now stated as what it actually protects: the domain performs no I/O and no rendering.
  `tests/unit/test_layering.py` enforces that version.

- **Action pin comments now name exact versions.** Four pins were labelled with moving
  aliases — `# release/v1` on `pypa/gh-action-pypi-publish`, `# v1` on
  `snok/install-poetry`, `# v6` on `codecov/codecov-action`, and `# v4` on
  `github/codeql-action` — which told a reviewer nothing about whether the pin was
  current. They now read `# v1.14.1`, `# v1.4.2`, `# v6.0.2`, and `# v4.37.3`. The pinned
  SHAs themselves are unchanged; only the comments were wrong.

- The base exception is now spelled `ReveilleError`. It had been `RevelleError` —
  missing the second `i` — since the first release, and as the documented catch-all for
  library consumers the typo sat directly on the public API surface. **No consumer code
  needs to change**: `RevelleError` remains importable as a deprecated alias resolving to
  the same class, so `except RevelleError` continues to catch every Reveille failure.
  Accessing it emits a `DeprecationWarning` naming the replacement and the removal
  version. The alias is removed in **v1.0.0**, where the public API becomes stable —
  correcting it now is the last opportunity to do so at no cost to users.

- `reveille.exceptions` now declares `__all__`, and its module docstring carries the full
  exception hierarchy.

- **Breaking (JSON output):** the derived metric previously reported as
  `bus_factor` is now `commit_concentration`. The computation is unchanged —
  the minimum number of contributors whose combined commit volume reaches 50
  percent of the total — but the old name claimed something the number does
  not measure. Bus factor is knowledge concentration: how much of the
  surviving code only one person understands. That is a property of line
  ownership, answerable only by `git blame` across every file, and commit
  counts are a weak proxy for it — a contributor making many small commits
  outranks one who wrote a subsystem in a few large ones, and work since
  rewritten still counts in full. The HTML summary card is relabelled
  "Commit Concentration" and the User Guide explains what the number does and
  does not support. Consumers reading the JSON `derived.bus_factor` key must
  update to `derived.commit_concentration`.

- Commit history is now read in a single `git log --numstat` subprocess,
  including per-commit line counts. The previous implementation obtained line
  counts through GitPython's `Commit.stats`, which spawns one `git diff` per
  commit and dominated runtime on any repository large enough to matter.
  Measured on Reveille's own repository, the read path drops from 7.2 ms to
  0.77 ms per commit — a 9.4x improvement that takes a 50,000-commit
  repository from roughly six minutes to under a minute. Output is unchanged:
  every commit, line count, timestamp, and resolved identity is identical to
  the previous implementation, including the treatment of binary files (zero
  lines), commits that changed no files (zero lines), and root commits
  (diffed against the empty tree). No configuration, flag, or API change.

### Fixed

- **`pip install reveille` printed a warning on every install.** The Typer dependency was
  declared as `typer[all]`, and Typer declares no extras at any version in the supported
  range, so pip emitted `WARNING: typer 0.27.1 does not provide the extra 'all'` — the
  first thing a new user saw. The extra was never load-bearing: `rich` and `shellingham`,
  what it used to pull, are ordinary dependencies of `typer` itself, and `typer-slim` is
  the variant that omits them. Verified at both ends of the range (0.18.0 and 0.27.1):
  neither declares an extra, and both install `rich` and `shellingham` regardless. The
  resolved dependency set is byte-identical — only the lock file's content hash changed.

- **The README documented a `reveille version` command that does not exist.** The version
  string is exposed as a global `--version` / `-v` flag; there is no `version` subcommand,
  so anyone copying the invocation out of the CLI reference got
  `No such command 'version'`. Found by running it rather than by reading it — every
  documentation guard in this release compares text to text, which is why it survived them
  all.

- **The User Guide claimed the four-field `.mailmap` form was unsupported.** It has been
  supported since the mailmap work landed earlier in this release, so the guide was
  telling users a capability they had did not exist. The claim appeared in two places —
  the identity-resolution walkthrough and the `reveille init --mailmap` reference, where
  the form was described as "marked as unsupported by Reveille in this release". Both now
  describe all four `gitmailmap(5)` forms, the most-specific-match precedence Reveille
  follows, case-insensitive matching, and the automatic folding of GitHub noreply
  addresses.

- **`CONTRIBUTING.md` claimed CI runs across Python 3.11 and 3.12.** The matrix has
  covered 3.11 through 3.14 since the support-policy change earlier in this release. It
  now refers to the support policy rather than restating a version list that will drift
  again.

- **A `RankingWeights` docstring contradicted its own code**, documenting a `1e-9`
  tolerance where the validator uses `1e-6`.

- **The muted text colour failed WCAG 2.1 AA contrast in both themes.** Light theme
  measured 3.04:1 against the page background and 2.85:1 against raised surfaces — the
  latter below even the 3:1 large-text threshold — and dark theme measured 4.12:1 and
  3.77:1, against a 4.5:1 requirement for normal text. Both tokens are corrected
  (`#8c959f` → `#69717a` light, `#6e7681` → `#7d8590` dark) and now clear AA on every
  surface while remaining visibly lighter than secondary text, so the visual hierarchy is
  unchanged. Contrast is now computed from the template's own CSS custom properties in
  the test suite rather than checked by eye, so a future palette edit cannot silently
  reintroduce the regression.

- A readable repository containing no commits at all now raises `EmptyRepositoryError`
  rather than `RepositoryError`. It had surfaced as a repository-access failure because
  `git log` errors on an unborn HEAD, which conflated "this repository is unreadable"
  with "this repository is empty" — the two states the new exit codes exist to separate.

- Reveille now ships the PEP 561 `py.typed` marker. The package has advertised the
  `Typing :: Typed` classifier since v0.5.0 while the marker was absent from every
  built distribution, so type checkers in downstream projects reported Reveille as
  missing library stubs and ignored its annotations entirely — the `mypy --strict`
  guarantee applied inside the project but delivered nothing to consumers of it.
  Installing this release makes Reveille's inline types visible to `mypy`, `pyright`,
  and any other PEP 561-aware checker with no change required on the consumer side.

- `make check-packaging` asserts the marker survives into both the wheel and the sdist,
  and runs in CI alongside the existing version-sync check. The defect persisted because
  nothing verified it; a claim the build does not check is a claim that silently stops
  being true.

- The email-only `.mailmap` form (`<proper@email> <commit@email>`) was parsed
  as a name-only entry, taking the literal text `<proper@email>` — angle
  brackets included — as the contributor's display name and leaving the address
  unmapped. It now replaces the address and preserves each commit's own name,
  which is what Git does.

- GitHub's two private-commit address forms are now folded together. An account
  whose history spans GitHub's 2017 change appears under both
  `username@users.noreply.github.com` and
  `12345678+username@users.noreply.github.com`, and aggregated as two separate
  contributors. The numeric account ID is stripped, so both forms resolve to one
  identity, and the ID no longer leaks into report output. A `.mailmap` entry is
  an explicit statement of intent and always takes precedence over this
  automatic folding; entries written against either form are honoured, the
  address as recorded on the commit taking priority. `--exclude-author` matches
  the raw address as well as the resolved one, so a value copied from `git log`
  continues to work.

- Note the scope of this fix: it merges an account's *noreply* addresses with
  each other. It cannot merge a noreply address with a personal address, since
  nothing in the commit data establishes that link. A contributor who commits
  both locally and through the GitHub web interface still needs a `.mailmap`
  entry to appear once; `reveille init --mailmap` generates an annotated
  template covering exactly this case.

---
## [0.6.0] — 2026-05-29

### Added

- `reveille init --mailmap` generates an annotated `.mailmap` template at the
  repository root alongside `reveille.toml` in a single invocation. The template
  documents the two-field form (name correction), three-field form (email alias
  to canonical identity), and four-field form (name and email alias, marked as
  unsupported by Reveille in this release), each with concrete real-world examples
  covering employer domain changes, GitHub noreply addresses, and name corrections.
  `--force` applies to both generated files. An existing `.mailmap` is silently
  skipped without error; `.mailmap` is a Git-native file and its presence is not
  treated as a conflict.
- `ProgressEvent` frozen dataclass introduced in `reveille.domain.models`.
  The pipeline progress callback signature changes from `Callable[[str], None]`
  to `Callable[[ProgressEvent], None]`. Each event carries the incoming stage
  label, elapsed time of the stage that just completed, and an optional
  items-processed count (commit count at the reading stage). The CLI stage
  spinner now displays per-stage elapsed time on completion lines. The service
  layer remains terminal-agnostic.
- `--format` flag added to `reveille generate`. Accepted values are `html`
  (default, existing behaviour), `json`, and `csv`. `--format json` produces
  a structured JSON file at the same path stem as the HTML output. The JSON
  payload contains repository metadata, ranked contributor statistics with all
  scoring fields, and derived health metrics. The raw commits list is excluded.
  Dates are serialised as ISO 8601 strings.
- `--format csv` added as an accepted output format, producing the ranked
  contributor table as a UTF-8 CSV file with BOM encoding. BOM ensures correct
  column rendering in Microsoft Excel on Windows without requiring a manual
  import wizard. Columns: rank, name, email, designation, tier, commits,
  lines added, lines deleted, net lines, active days, last commit date,
  composite score, percentile.

### Changed

- CodeQL security scanning and OpenSSF Scorecard workflows added to the repository.
  CodeQL scans Python source on every pull request and push to main. Scorecard
  publishes an automated security health score to the OpenSSF API on every push
  to main, enabling the Scorecard badge and providing a verifiable third-party
  security signal for enterprise evaluators.

### Fixed

- `--output` path resolution hardened against upward traversal sequences.
  Paths containing `..` components are rejected at the CLI boundary with a
  non-zero exit and an actionable diagnostic. Resolved output paths that fall
  outside the repository root emit a stderr warning rather than an error,
  making cross-boundary writes auditable in CI environments without restricting
  legitimate use cases such as writing reports to a shared output directory.
- Contributor display names and other user-controlled strings sourced from Git
  commit metadata are now sanitised before embedding as Plotly trace labels.
  HTML tags are stripped via a compiled regex, null bytes are removed, and
  surrounding whitespace is trimmed. Content-safe characters (ampersands,
  parentheses, hyphens, apostrophes) are preserved. Applied at every trace
  embedding site across all chart builders and the heatmap payload.

---

## [0.5.1] — 2026-05-26

### Fixed

- Internal `__version__` constant corrected to `"0.5.1"`. The v0.5.0 release
  was published with the constant still reading `"0.4.1"`, causing
  `reveille --version` to report the wrong version despite the correct package
  metadata being present on PyPI. A `check-version` Makefile target has been
  added to the `ci` recipe to enforce parity between `pyproject.toml` and
  `__init__.__version__` on every future pull request.

---

## [0.5.0] — 2026-05-19

### Added

- `.mailmap` alias resolution applied in `GitReader` before contributor
  aggregation. Contributors who have committed under multiple email
  addresses are now correctly unified under their canonical identity
  as declared in `.mailmap`. Repositories without a `.mailmap` file
  are unaffected. The four-field `.mailmap` form is not yet supported
  and is documented as a known limitation.
- Per-contributor weekly commit frequency chart added as a new report
  section between the aggregate commit timeline and the contributor
  rankings table. Each contributor is represented as a separate trace,
  enabling direct comparison of burst contributors versus sustained
  low-volume engagement across the analysis window.

### Changed

- Pre-commit hooks for ruff and mypy converted to `repo: local` configuration.
  Hooks now execute inside the project's Poetry virtualenv, ensuring exact
  version parity with the CI pipeline and eliminating the `additional_dependencies`
  maintenance burden in the mirror-based hook configuration.
- PyPI development status classifier updated from `3 - Alpha` to `4 - Beta`.
  Added `Intended Audience :: Information Technology` and
  `Topic :: Software Development :: Build Tools` classifiers.

### Fixed

- `validate` command now implements its documented contract in full. In
  addition to confirming the target path is a readable Git repository, it
  verifies that at least one commit is reachable on the default branch.
  Repositories with no commits exit with a non-zero status and a diagnostic
  message, making the command reliable for CI pre-flight checks.

---

## [0.4.1] — 2026-05-12

### Fixed

- Activity heatmap no longer renders as a solid blue fill for years in which
  the selected contributor has no commits. Plotly's default auto-ranging
  collapsed a flat-zero dataset to an arbitrary scale centred at zero,
  mapping all cells to a non-transparent colour and producing a negative
  colour bar axis. Explicit `zmin` and `zmax` anchors in the Plotly trace
  now ensure zero always resolves to the transparent stop in the colorscale,
  correctly displaying empty years as a blank grid.

---

## [0.4.0] — 2026-05-12

### Added

- Activity heatmap redesigned as a GitHub-style year-navigable grid.
  Rows represent days of the week (Monday–Sunday); columns represent
  calendar weeks. Year tabs derived from the analysis window allow
  switching between calendar years without regenerating the report.
  A contributor dropdown provides per-contributor views alongside the
  default aggregated view. Leap years are handled correctly through
  UTC-based date arithmetic. The four-spec embed (daily/weekly/monthly/
  yearly) is replaced by a single compact daily-count JSON payload,
  reducing embedded heatmap data size proportional to the number of
  years in the analysis window.

### Removed

- `--heatmap-granularity` CLI flag removed. The concept of switching
  between weekly/monthly/yearly chart structures is superseded by year
  navigation within a single canonical grid layout.
- `heatmap_granularity` TOML key removed from `ReportConfig` and the
  `[report]` section of `reveille.toml`. Existing configuration files
  containing this key are unaffected — the key is silently ignored by
  the TOML parser.
- `HeatmapGranularity` type alias removed from `reveille.domain.models`.

---

## [0.3.3] — 2026-05-12

### Added

- `reveille help` command that displays the top-level help text listing all
  available commands and global options. Supplements the existing
  `reveille --help` flag with a subcommand form that matches the instinctive
  typing pattern for users familiar with Git-style CLIs.
- `-h` accepted as a short form of `--help` on all commands. `reveille -h`,
  `reveille generate -h`, `reveille init -h`, and `reveille validate -h` all
  display the relevant help text. Implemented via Click's `help_option_names`
  context setting, which propagates the alias to every subcommand without
  per-command wiring.

### Fixed

- Upgraded Typer from `^0.12.0` to `^0.18.0` and removed the `click <8.3.0`
  upper bound. Click 8.3.0 (released September 2025) introduced a breaking
  change to `Parameter.make_metavar()` that caused a `TypeError` whenever
  Reveille attempted to render help output — including on bare `reveille`
  invocations due to `no_args_is_help=True`. Typer 0.18.0 restores full
  Click 8.3.x compatibility.

---

## [0.3.0] — 2026-05-08

### Added

- Progress indicator for `reveille generate`. Stage-level status lines
  are emitted to stderr as the pipeline advances through reading commit
  history, aggregating contributor statistics, ranking contributors, and
  rendering the report. Each stage animates until complete, then resolves
  to a static completion line. Stderr is used so stdout remains clean for
  scripting. Implemented via an optional `on_progress` callback on
  `generate_report`; the service layer remains unaware of the CLI.
- `reveille generate` auto-discovers `reveille.toml` at the current working
  directory when `--config` is not provided. A fully commented file applies
  all built-in defaults. A partially configured file applies only the keys
  present; absent keys fall back to defaults. A malformed file exits with a
  non-zero status, a parse error detail, and an explicit remediation hint to
  correct the syntax or regenerate the file with `reveille init --force`.
  The `--config` flag remains available for non-standard file names and
  paths.

### Changed

- Black removed as a development dependency. `ruff format` is now the
  sole formatter. `ruff format` has been Black-compatible since Ruff v0.2.0;
  running both was redundant. The `ruff-format` pre-commit hook replaces
  the `psf/black` hook at the same `ruff-pre-commit` revision.

### Fixed

- `reveille init` now validates that the current working directory is a
  Git repository root before writing the configuration file. Previously
  the command wrote the file unconditionally, producing a configuration
  that referenced a non-repository path and could not be used with
  `reveille generate`. Running `init` outside a repository root now exits
  with a non-zero status and a diagnostic message.

---

## [0.2.0] — 2026-05-06

### Added

- `reveille init` command that writes a fully annotated `reveille.toml`
  to the current directory with all configuration keys present, documented
  inline, and set to their defaults. Eliminates the need to consult
  documentation when beginning to customise the tool.
- `--output` flag for `reveille init` to write the configuration file to
  a non-default path.
- `--force` flag for `reveille init` to overwrite an existing configuration
  file without prompting.
- Client-side heatmap granularity toggle. All four heatmap specs (daily,
  weekly, monthly, yearly) are embedded in the HTML output. Toggle buttons
  allow switching between granularities via `Plotly.react()` without a page
  reload. The `--heatmap-granularity` flag controls the default view on open.
- Daily heatmap granularity. `_build_heatmap_daily` produces a GitHub-style
  layout with one cell per calendar day. The rolling window defaults to 365
  days back from the analysis window end to prevent excessive chart width.
  Available as the fourth granularity option alongside weekly, monthly,
  and yearly.

### Fixed

- CHANGELOG link in README replaced with absolute GitHub URL, resolving
  a broken relative path on the PyPI project page.
- MIT Licence link in README replaced with absolute GitHub URL, resolving
  a broken relative path on the PyPI project page.
- `reveille init` template corrected to include `"daily"` as an accepted
  `heatmap_granularity` value with inline usage guidance, consistent with
  the other three granularity options.
- Contributor ranking now correctly handles tied composite scores. Previously,
  contributors with identical composite scores all received the lowest percentile
  in their group, causing equally active contributors in small teams to be
  assigned the Private designation regardless of their output. Rank computation
  now uses `bisect.bisect_left`, which applies lower-bound percentile semantics
  and is O(log n) per lookup rather than O(n).
- `assign_tier` unreachable fallback removed. The function previously contained
  a final return of the undocumented designation "Recruit" that could never be
  reached. An `AssertionError` is now raised in its place to make any future
  `_TIER_BOUNDARIES` misconfiguration immediately visible.
- Daily heatmap chart generation unified through the `_build_heatmap_chart`
  dispatch function. The embedded daily spec and the client-side toggle path
  previously used different `window_end` anchors when `--until` extended beyond
  the latest commit date, producing silently divergent charts. Both paths now
  use `analysis_until` as the anchor.
- Exception handling in `Renderer.__init__` narrowed from bare `Exception` to
  `TemplateNotFound`, `TemplatesNotFound`, and `OSError`. Unexpected exceptions
  now propagate without being wrapped, preserving diagnostic information at the
  CLI boundary.
- `GitReader.aggregate_contributor_stats` signature corrected: `window_start`
  and `window_end` parameters documented as "stored on the returned stats" were
  never used in the function body. Both parameters have been removed and all
  call sites updated.
- `--min-commits 1` on the CLI now correctly overrides a higher `min_commits`
  value set in a `reveille.toml` configuration file. Previously, the value
  `1` was treated as equivalent to "flag not provided," causing the config
  file value to win silently and violating the documented CLI precedence rule.
  The parameter now uses `None` as its sentinel, allowing explicit `1` to be
  distinguished from the absence of the flag.
- `HeatmapGranularity` type alias consolidated to `reveille.domain.models`,
  eliminating a triplicate definition across `config.py`, `renderer.py`, and
  the TOML validation block. Both layers now import the canonical definition
  from the domain; the validation tuple is derived via `get_args` so it stays
  in sync automatically. The error message for invalid TOML values now lists
  accepted options derived from the type.
- `RankingWeights` sum validation tolerance relaxed from `1e-9` to `1e-6`.
  The previous threshold was unnecessarily strict for user-supplied decimal
  weights, where IEEE 754 rounding could plausibly produce deviations
  approaching `1e-9` despite representing an exact decimal sum of `1.0`.

---

## [0.1.1] — 2026-04-30

### Fixed

- Documentation link in README now points to the absolute GitHub URL for
  `docs/USER_GUIDE.md`, resolving a broken relative path on the PyPI project page.
- Makefile recipe indentation corrected from spaces to tabs, resolving
  `missing separator` errors on strict Make implementations (PR #16).

---

## [0.1.0] — 2026-04-30

### Added

- Project README covering installation, quickstart, CLI reference,
  contributor ranking system, configuration schema, and contribution guidelines.
- Comprehensive User Guide at `docs/USER_GUIDE.md` covering every CLI flag,
  every TOML key, the ranking algorithm in plain language, report interpretation
  guidance, and practical patterns for common use cases.
- `pyproject.toml` with full Poetry configuration and tool settings
  for ruff, mypy, pytest, and coverage.
- `poetry.lock` for reproducible dependency resolution.
- `.gitignore` scoped to a Python CLI project using Poetry.
- Domain models: `Commit`, `ContributorStats`, `RankedContributor`,
  `RepositoryMetadata`, `ReportData`.
- Domain exception hierarchy under `reveille.exceptions`.
- Configuration models: `ReportConfig`, `RankingWeights` with validation.
- `GitReader` adapter with full integration test coverage.
- Ranking engine with weighted composite scoring and tier assignment.
- `Renderer` adapter, Jinja2 HTML template, and report service.
- Typer CLI with `generate`, `validate`, and `version` commands.
- TOML configuration file support with full CLI flag precedence.
- Dark mode toggle with localStorage persistence.
- Heatmap granularity control: `weekly`, `monthly`, `yearly` views,
  exposed as `--heatmap-granularity` CLI flag and TOML key.
- Commit share and lines share donut charts.
- Tier badges in the contributor ranking table with solid fill for
  tiers III–VII and outlined style for tiers I–II.
- Score bar with gradient fill and comma-formatted numeric columns.
- `pytest-timeout` added to the development dependency group with a
  120-second global ceiling.
- GitHub Actions CI workflow running lint, typecheck, and test jobs in
  parallel across Python 3.11 and 3.12.
- Makefile with standard development targets.
- Pre-commit configuration with ruff, black, and mypy hooks.
- MIT licence.

### Changed

- Tier designation strings updated to a consistent NATO-aligned military
  rank progression: Private, Corporal, Sergeant, Lieutenant, Captain,
  Major, Commander. The previous set mixed military terminology with
  professional titles inconsistently. Commander is retained at tier VII.
- Heatmap x-axis coercion fixed: all three heatmap builders now set
  `xaxis.type` to `"category"`, preventing Plotly from silently treating
  ISO 8601 label strings as timestamps. The weekly builder's column
  labels changed from `.isoformat()` to `.strftime("%b %d")`.
- `addopts` in `pyproject.toml` stripped of runtime flags (`-n auto`,
  coverage instrumentation). Parallelism and coverage are now supplied
  explicitly at the call site in the Makefile and CI workflow.
- Coverage `data_file` path corrected from `.coverage_data/.coverage`
  to `.coverage`, eliminating a worker deadlock under `pytest-xdist`.
- `test_output_file_has_no_external_script_tags` rewritten to use a
  targeted regex against `<script[^>]+src=["']https?://` rather than a
  bare substring check, eliminating a false positive against the embedded
  Plotly bundle and a `difflib` O(n²) hang on assertion failure.
- Module-level `_PLOTLY_JS_BUNDLE` constant introduced in the renderer,
  replacing a per-call `plotly.offline.get_plotlyjs()` invocation.
  Reduces end-to-end test suite runtime from approximately 40 minutes
  to under two minutes.
- Pre-commit ruff hook revision updated from `v0.14.5` to `v0.15.7`.
  Hook identifier updated from the legacy `ruff` alias to `ruff-check`.
- Weekly commit timeline x-axis coercion fixed: `xaxis.type` set to
  `"category"` and `tickangle` to `-45`, eliminating timestamp-format
  tick labels produced by Plotly's implicit date coercion.

---

[Unreleased]: https://github.com/varaprasadchilakanti/reveille/compare/v0.11.0...HEAD
[0.11.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.11.0
[0.10.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.10.0
[0.9.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.9.0
[0.8.1]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.8.1
[0.8.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.8.0
[0.7.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.7.0
[0.6.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.6.0
[0.5.1]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.5.1
[0.5.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.5.0
[0.4.1]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.4.1
[0.4.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.4.0
[0.3.3]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.3.3
[0.3.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.3.0
[0.2.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.2.0
[0.1.1]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.1.1
[0.1.0]: https://github.com/varaprasadchilakanti/reveille/releases/tag/v0.1.0
