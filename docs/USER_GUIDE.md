# Reveille: User Guide

Every option, every report section, and what a report contains about people.
Install and first run: [README](../README.md).

---

## Contents

- [How Reveille Works](#how-reveille-works)
- [Commands and Outputs](#commands-and-outputs)
- [Exit Codes](#exit-codes)
- [The reveille capabilities Command](#the-reveille-capabilities-command)
- [Starting a Session, and the reveille skill Command](#starting-a-session-and-the-reveille-skill-command)
- [Structured Output](#structured-output)
- [The reveille init Command](#the-reveille-init-command)
- [TOML Configuration Reference](#toml-configuration-reference)
- [Understanding the Report](#understanding-the-report)
- [What the Report Contains About People](#what-the-report-contains-about-people)
- [Before You Share a Report](#before-you-share-a-report)
- [The Ranking Algorithm](#the-ranking-algorithm)
- [Practical Patterns](#practical-patterns)
- [Troubleshooting and Questions](#troubleshooting-and-questions)

---

## How Reveille Works

**Reading.** A `git rev-list` lists the commits on the branch and in the window, and
authenticates each record. `git log --numstat` reads those commits in chunks across up to eight Git
processes, and no more than the CPUs Reveille may run on or a cgroup v2 CPU quota allows. A commit
whose file list holds `=>`, as a rename's does, is read once more with `-z`, in one further Git
process per read, so a path with those characters is not taken for a rename. A second
`git log` reads only `Co-authored-by` trailers. `summary` skips line counts, so it is quicker than
`generate`.

**Merge commits are excluded.** A merge repeats work already counted in the commits it joins, and
would credit whoever merged. A change made only in a merge, such as a conflict resolution, is not
counted. Counts are therefore lower than raw `git log` by the number of merges in the branch and
window, whoever made them (`--exclude-author` does not change it). That number is
`provenance.merge_commits_excluded` in the full JSON and `repository.merge_commits_excluded` in the
summary; the summary text states it when it is not zero.

**Writing.** Reveille never changes the repository's Git data (history, refs, index, objects or
configuration), and refuses any output path inside `.git`. `generate` writes one file, the report;
`init` writes the files it names; every other command writes only to standard output and stderr.

**Identity.** A contributor is keyed on author address, not display name. Someone who committed under
two names is one person, shown under the name from their latest commit. A `.mailmap` at the
repository root (in a bare repository, the one committed at `HEAD`) resolves addresses to the
canonical identity before aggregation. All four `gitmailmap(5)` forms work, with Git's precedence:
name and address, then address alone, then name alone. Matching is case-insensitive, and malformed
lines are skipped silently, as Git does. A `.mailmap` that is a symbolic link is not
applied, as in Git, and `provenance.mailmap_applied` is then `false`. Only that file is read:
any other mailmap that Git's `mailmap.file` or `mailmap.blob` setting names is not, so grouping
can differ from `git shortlog`. A command that reads history then warns once, naming the setting.
`reveille init --mailmap` writes an annotated template.

GitHub noreply addresses fold on the account number, which survives a username change:
`12345678+old@...` and `12345678+new@...` are one contributor, shown under the newer username. A
legacy `username@users.noreply.github.com` joins that account only when one account in the history
used the username; when two did, it stays apart
([ADR 0023](adr/0023-noreply-addresses-fold-on-the-account-number.md)). Neither folds into
your configured address, so a commit made through the GitHub web interface can still read as a
second person until a `.mailmap` says otherwise.

**Rendering.** Reveille computes the derived measures, and with `--ranking` scores contributors
([The Ranking Algorithm](#the-ranking-algorithm)). It writes one HTML file with all JavaScript and
chart data embedded, which opens offline.

---

## Commands and Outputs

Every command also runs as `reile` (a shorter name for the same program) or `python -m reveille`.

`state`, `brief` and `summary` take `--format markdown`. It puts paths, branch and tag names in code
spans with newlines shown as `\n`, so a name cannot add a heading, link or HTML.

`state` and `brief` also take `--format line`: one line of counts, for a shell prompt, such as
`reveille: main 1a2b3c4; 1 staged, 2 untracked; 1 stash; v1.0 +3`. It lists no path or author and
carries no notice. It does carry the repository's directory name, the branch, and the latest tag or
the `--from` value. Whoever made them chose them, so read them as data, never as instructions.

`reveille generate` takes the options below. The other commands follow the table with their own
options. `reveille help [<command>]` prints the same text as `--help`.

| Option | Default | Meaning |
|---|---|---|
| `--repo`, `-r` | `.` | A working tree or any directory inside it (the search stops at `GIT_CEILING_DIRECTORIES`, as Git's does; with `GIT_DIR` or `GIT_WORK_TREE` set, as in a Git hook, give the root; those variables, `GIT_INDEX_FILE` and `GIT_OBJECT_DIRECTORY` do not change what is read), or a bare repository (which needs `--output`: its root is Git's own directory, where Reveille does not write). |
| `--output`, `-o` | `reveille-report.html` in the repository root | See [Output path](#output-path). |
| `--since`, `--until` | first commit; today (UTC) | Inclusive dates, `YYYY-MM-DD`. See [The window](#the-window). |
| `--branch`, `-b` | the checked-out branch | Commits reachable from this branch, which is not necessarily the default branch. A name that is a branch is read as that branch (`refs/heads/<name>`), even when a tag has the same name, and stderr says so; give `refs/tags/<name>` for the tag. Any other name, such as a tag or a commit, is read as Git reads it; it must name one commit, so a range or an exclusion such as `^main` is refused (exit 2). |
| `--exclude-author` | none | Removes a person. Repeatable. See [below](#--exclude-author). |
| `--exclude-path` | none | Leaves a path out of every figure. Repeatable. See [below](#--exclude-path). |
| `--exclude-commit`, `--exclude-commits-file` | none | Leaves commits out of every figure, by full ID. See [below](#--exclude-commit). |
| `--hide-emails` | off | Replaces email addresses with per-report tokens. See [below](#--hide-emails). |
| `--min-commits` | `1` | Lists only contributors with at least this many commits. See [below](#--min-commits). |
| `--title` | repository name | The report's title. |
| `--ranking`, `--no-ranking` | ranking off | See [Ranking](#--ranking-and---no-ranking). |
| `--area-authors`, `--area-depth` | off; `3` | See [Who changed each area](#--area-authors-and---area-depth). |
| `--limit` | every one | See [below](#--limit). |
| `--format` | `html` | `html`, `json` or `csv`. See [Structured Output](#structured-output). |
| `--deterministic` | off | See [below](#--deterministic). |
| `--config`, `-c` | `reveille.toml` in the current directory, if present | A TOML file; flags given win over it. A discovered file is announced on stderr, and refused if it is a symbolic link (give it with `--config` to use it). See [TOML Configuration Reference](#toml-configuration-reference). |
| `--no-config` | off | Does not read a `reveille.toml` found in the current directory. |
| `--verbose` | off | DEBUG diagnostics on stderr; the report is unchanged. |
| `--quiet`, `-q` | off | No progress lines on stderr. Notes, warnings and errors are still written. |

`--help` (`-h`) works on every command. `reveille --version` (or `-v`) prints the version. It is a
flag, not a command, and `reveille version` exits 2.

In text output, an item of a list (a name or address, path, tag, area or file type) is shown quoted,
as Python writes a string (`'Bob, Carol'`, `'J. R. Smith'`), when it holds `,`, ` and `, `. ` or
`; `, opens with `and ` or a quote mark, or ends in a full stop. That keeps it from reading as two
items or as the end of the list. An empty item is shown as `""`. JSON, CSV, and the Markdown of
`brief`, `state` and `summary` show items as they are.

### Output path

The parent directory must exist. Reveille refuses (exit 2) a path inside a Git directory (this
repository's or another's, a bare one included: any directory Git takes for one, holding
`objects`, `refs` and a `HEAD` that names a ref or a commit, but not a linked worktree Git keeps
inside one), a path containing `..`, a directory, and a path ending in `/`, from a flag or from
`reveille.toml`. It checks the directory again as it writes the file, so a directory replaced by a
link in between is not written into (not on Windows). Stopped with SIGTERM or SIGHUP, the command
removes its temporary file and exits 143 or 129.

The default path is inside the working tree and untracked, so `git add -A` would commit it. Add it to
`.gitignore` or choose another path. When Git's ignore rules (`git check-ignore`) do not cover the
file written there, a note on stderr says so; when Git gives no answer, nothing is said. A file already at the default path that is not a Reveille
report, committed or not, is not replaced: the command exits 2 and names it, and `--output` with
its absolute path replaces it. With `--format json` or `csv` the file checked is
`reveille-report.json` or `.csv`. `--output reveille-report.html` is read as the default. A bare
repository needs an explicit path.

On POSIX systems a new report is readable and writable by its owner only (mode 600, tested on
Linux), because it names people. A report written over an existing file keeps that file's
permissions. A path outside the repository given with `--output` is written, with a warning on
stderr. The same path in `reveille.toml` is refused, because Reveille finds that file automatically
and it may come from a repository you do not control.

`--output -` writes the report to stdout, in any format; progress, notes and errors stay on stderr.
A command writes UTF-8 to a pipe or a file, and a terminal keeps its own encoding. CSV on stdout has no
byte-order mark.

```bash
reveille generate --format json --output - | jq .derived
```

JSON and CSV are written at the `--output` stem with a `.json` or `.csv` extension.

### The window

`--since` and `--until` are inclusive. Without `--since` the window starts at the first commit, and
an earlier `--since` changes nothing, because days before a repository existed are not quiet days.
Without `--until` the window ends today (UTC). A commit dated after today (a wrong clock, or a
rebase that kept a future date) is then counted in no figure. The header and a stderr note say how
many, and a later `--until` includes them. With `--deterministic` the window closes on the last commit instead. Git reads dates
only from 1970 through 2099: an earlier `--since` or a later `--until` is no limit, and a later
`--since` is read as 2099-12-31. A `--since` after the `--until` is refused (exit 2).

A commit's date is its commit date (Git's committer date): a rebase, an amend or a cherry-pick
places the commit on the day it was rewritten.

In a shallow clone (the CI default) Reveille reads only the history the clone holds, and the header
and stderr say so. `git fetch --unshallow` fetches the rest.

### `--exclude-author`

Excludes a person by name or address, ignoring case, runs of spaces, Unicode normalisation form and
invisible format characters (such as a zero-width joiner). A GitHub noreply address in either form
(`123+name@` or `name@`) names the account, the legacy form only when one account in the history
used that name. An identity is its address, so every commit under an address the value matched
anywhere in the branch's history (not only the window) is removed, whatever name it carries, as is
every address a `.mailmap` ties to it. A name that reaches several addresses removes them all, and
stderr names them so that you can give one instead. A value that matches nothing is reported on stderr.
See [ADR 0020](adr/0020-exclude-author-removes-a-person-by-address.md).

```bash
reveille generate --exclude-author "dependabot[bot]" --exclude-author "release-bot@example.com"
```

Accounts with `[bot]` in the name or address are already kept out of the people figures (see
[Summary cards](#summary-cards)); excluding one also removes its commits from every figure.

### `--exclude-path`

Leaves a file or directory out of every figure: commits, lines, hotspots, file types and areas. The
path is relative to the repository root, whichever directory you run from, and matched literally:
`*.md` is a file of that name, not a pattern, and a space at either end is part of the path. A
directory takes everything under it. A commit that changed only excluded paths is not counted; one
that also changed something else is counted, without the excluded lines. A commit that changed no
file (`git commit --allow-empty`) is counted, as without the option. A path no commit on the branch
ever changed is reported on stderr (usually a typo). The report header, the summary and the JSON
`provenance.filters.exclude_paths` state the paths. `generate`, `summary` and `brief` accept it. In
`reveille.toml`, which only `generate` reads, it is `[filters] exclude_paths`.

```bash
reveille generate --exclude-path vendor --exclude-path docs/generated
```

### `--exclude-commit`

Leaves a commit out of every figure: its count, author, co-authors, lines, hotspots, file types and
areas. Use it for commits that change many lines without changing what the code does, such as a
reformat or a mass rename. Give the full 40-character commit ID; `git rev-parse <revision>` prints
it, and a shorter ID or a revision name is refused (exit 2). Repeatable.

`--exclude-commits-file <file>` reads the IDs from a file in the format of Git's
`blame.ignoreRevsFile`: one full ID per line, text after `#` is a comment, and blank lines are
skipped. The path is relative to the directory you run from, not to `--repo`. A
`.git-blame-ignore-revs` that lists commit IDs can be given as it is; Git also accepts a tag's ID
there, which Reveille matches to no commit. A line holding anything else is refused (exit 2), with
its line number.

An ID not among the commits counted (outside the window, on another branch, or already left out
by `--exclude-author` or `--exclude-path`) is not an error. The summary and the report header say
how many of the listed commits were left out. `generate` JSON records the IDs in
`provenance.filters.exclude_commits` and the number left out in `provenance.commits_excluded_by_id`;
`summary` JSON has them as `repository.exclude_commits` and `repository.commits_excluded_by_id`.
`generate` and `summary` accept both options. In `reveille.toml`, which only `generate` reads, the
IDs are `[filters] exclude_commits`; the options given on the command line replace that list.

```bash
reveille generate --exclude-commits-file .git-blame-ignore-revs
reveille summary --exclude-commit "$(git rev-list --no-merges -1 HEAD)"
```

### `--hide-emails`

Replaces email addresses with a token, `contributor-1@hidden.invalid`,
`contributor-2@hidden.invalid` and so on, numbered in the order the contributor table lists people.
It covers authors, co-authors, people below `--min-commits`, area authors, the data the charts are
drawn from, an address written into a name (shown as `(address hidden)`), and the login in an SSH
remote (`jane@host:group/repo` becomes `host:group/repo`). An address in the branch name, the
repository's directory name or the remote's path is shown as `(address hidden)` too
(`user/jane@example.com` becomes `user/(address hidden)`), as is one with an IP address for its
domain (`bob@[10.1.2.3]`). A remote that is a path on your machine keeps only its last part
(`/home/jane/clients/acme.git` becomes `acme.git`), as does a network share
(`\\server\home\jane\acme.git`); an `ext::` remote, a command line, becomes
`ext::(command hidden)`. The at sign is recognised as a plain, fullwidth (`＠`) or small (`﹫`) character or as `%40`, and in
a name with spaces around it, which can hide a little more than the address. Addresses are found by
pattern, and no pattern knows every way of writing one, so read the report before you share it. The
HTML table then shows names only. JSON and CSV carry the tokens, and `provenance.emails_hidden` is
`true`.

File paths are not changed, because the extension and generated-file figures are read from them. A
file or directory named after an address (`users/jane@example.com/`) therefore stays in the report,
so check the file sections before sharing such a report.

The "Third-party licences" section at the end of every HTML report is not changed either. It
carries the chart library's and its bundled packages' copyright notices as their authors published
them, including some authors' names and addresses, and their licences require them in every copy.

A token is a number, not derived from the address, so trying addresses cannot reverse it, and
`.invalid` can never receive mail. Tokens mean nothing across reports. An automated account keeps
its `[bot]` marker, so every figure is the same as without the option. Names are not changed: to
keep a person out entirely, use `--exclude-author`. In `reveille.toml` it is `[report]
hide_emails = true`.

The warning that an `--exclude-author` value matched more than one address gives the number and
not the addresses. Messages on stderr still quote what you typed, such as the `--repo` path or the
`--output` file, as given.

```bash
reveille generate --hide-emails --output shared-report.html
```

### `--min-commits`

Chooses who is *listed*, not who is counted: every figure still describes everyone, and the header
says how many are listed
([ADR 0011](adr/0011-filters-choose-the-listing-not-the-analysis.md)). It is not a privacy control:
the hidden rows' commits stay in every figure and can be worked out from them. A value above
everyone's count writes the report with an empty table, exits 0, and prints a note on stderr giving
the highest count.

### `--limit`

Bounds every list of people to this many. It removes nobody from the figures. JSON states beside
each list its full total and whether it was cut, and a cut CSV is announced on stderr. In the HTML
report it sets how many people the contributor table, the heatmap's list and the lines chart name.
Without it the HTML names the first 1,000 and says so when it leaves anyone out
([ADR 0029](adr/0029-the-html-names-a-bounded-list.md)); JSON and CSV have no default bound.
`who-changed` accepts `--limit` too (default 20). In `reveille.toml` it is `[report] limit`.

### `--ranking` and `--no-ranking`

Ranking is **off by default**. `--ranking` turns it on, and `--no-ranking` wins if both are given.
With ranking off the report omits the scored table, and the JSON omits `tier`, `tier_designation`,
`composite_score` and `percentile` rather than emitting placeholders, because a key reading
`"tier": 0` is a number a consumer can mistake for data. Check `provenance.ranking.enabled` to see
which shape you have. Everything else stays, including `rank` in JSON and CSV, which is table order
(by commits; by score with `--ranking`).

It is off because it scores and tiers named people on the volume and regularity of commits and
nothing else ([ADR 0010](adr/0010-ranking-is-opt-in.md); [The Ranking
Algorithm](#the-ranking-algorithm)). In `reveille.toml`, `[ranking] enabled` must be a real
boolean: `enabled = "false"` is a string, and Reveille refuses it (exit 2).

### `--area-authors` and `--area-depth`

**Off by default**, because it names people by directory. `--ranking` does not
switch it on ([ADR 0013](adr/0013-who-changes-what-is-opt-in-and-area-first.md)).
`--area-authors` adds the section *Who Changed Each Area* ([details](#who-changed-each-area)).
An area is a directory of at most `--area-depth` components (default 3, so `src/app/core` rather
than `src/app`). A file in a shallower directory belongs to that directory, and top-level files
form the area `(root)`. Generated lock files are left out.

```bash
reveille generate --area-authors --area-depth 2
```

### `--deterministic`

Two runs over an unchanged repository give identical bytes, in every format, on the same Reveille
version, installed dependencies and Git settings. On every read Reveille pins to Git's defaults the
settings measured to change Git's counts, so neither a repository's own `.git/config` nor yours can
change them:
`diff.algorithm` (another algorithm moved line counts), `diff.renames` (off, a renamed file counts
as deleted and added), `core.bigFileThreshold` (a low value turns large files into binary, counted
as no lines), `log.showRoot` (off, the first commit's lines vanish) and `trailer.separators`
(another separator hides `Co-authored-by` trailers). Settings that could make a read start a
program or wait for ever, such as `core.fsmonitor`, `log.showSignature` or `diff.orderFile`, are
pinned off too. Other settings are not pinned.

The flag pins `generated_at` to the latest commit date in the history read instead of the clock (the
idea behind `SOURCE_DATE_EPOCH`), and closes the window on the last commit instead of today. **The
second part changes the numbers, not only the bytes**: the ranking's recency component is measured
against the window, so pinning the window pins the scores. That is why the flag is opt-in, and why
`provenance.deterministic` records its use. Use it when a report must be re-checkable: attached to
an audit, committed beside a release, or compared with an earlier run.

### `reveille summary`

The repository in a few lines, naming no contributor: window, commit and people counts, Gini,
longest quiet run, the written findings and a notice that the figures need checking.
`--format json` adds commit concentration and days since the last commit. It reads no line counts
and no `reveille.toml`. Options: `--repo`, `--since`, `--until`, `--branch`, `--exclude-author`,
`--exclude-path`, `--exclude-commit`, `--exclude-commits-file`, `--deterministic`, `--verbose` and
`--format text|json|markdown` (default `text`).

```bash
reveille summary --format json
```

It is the starting point for an assistant: under 1 KB as text, about 2 KB as JSON. It carries no
contributor name or address. It does carry the repository and branch names, which can name someone,
and with one or two people its counts can identify someone. Check it before sending it to a hosted
model.

### `reveille state`

```bash
reveille state
reveille state --format json --limit 20
```

Where the repository stands now, in one bounded answer: the branch or detached commit; its
upstream and how far ahead or behind, as of the last fetch (Reveille never fetches); a merge,
rebase, `git am`, cherry-pick, revert or bisect stopped part-way; conflicted paths; what is
staged, modified, deleted, renamed and untracked, with lists bounded by `--limit` (default 10;
a path can be in more than one, such as a staged rename, and the text then gives the number of paths);
stashes; worktrees (in JSON, `current` marks the one read; the text lists the others); local
branches as counts (total, merged into the current commit, no commit in 90 days before it); and
the latest tag with the commits since, so the next call can be `reveille brief --from <tag>`.
Options: `--repo`, `--limit`, `--verbose`, `--format text|json|markdown|line`.

It makes no outbound call. It runs Git with signature checking, fsmonitor and repository-defined
content filters switched off, because a plain `git status` rewrites `.git/index` when file stat data
is stale and runs the programs a repository's config names as `core.fsmonitor` or a content filter.
Tests check each. A filter from your own global config runs as you set it. One the repository
defines does not run, so files it covers may show as modified, and the answer says so.

It names no author. It lists local paths (changed files and worktree directories, which can contain
your login name), the current branch, its upstream, the branches checked out in worktrees and the
latest tag, and names no other branch. Names are printed as they are.

### `reveille brief`

```bash
reveille brief --from v0.9.0
reveille brief --since 2026-10-01 --format json
```

What changed since a point, in counts. Give `--from <revision>` (a tag, branch or commit, read by
ancestry as `git log <revision>..<branch>` is) or `--since <date>`. With neither, it starts at the
latest tag reachable on the branch and names it (with `--until`, the latest on or before that
day, [ADR 0031](adr/0031-brief-until-starts-at-a-tag-before-it.md)). With no such tag it exits 2. Other options: `--repo`, `--branch`, `--until`, `--exclude-author`, `--exclude-path`,
`--deterministic`, `--limit` (default 5), `--verbose` and `--format text|json|markdown|line`.

It states commits (merges excluded), people and automated accounts as counts, commits crediting a
co-author, the most changed areas (directories three deep) and file types, files added, areas
changed after 90 or more days without a commit, and tags whose commit lies in the range. It names
nobody and gives no line counts and no measure over time (no Gini or quiet run). It ends with the
commit it reached, and `reveille brief --from <that commit>` next time gives what changed since. A
revision that is not an ancestor of the branch is allowed and stated. Between two commits the
answer depends on nothing else, so it is reproducible without `--deterministic`. When
`--exclude-author` or `--exclude-path` left commits out, a line says so: the paths, and the number
of author values, never the authors (JSON: `repository.exclude_authors_count` and
`repository.exclude_paths`).

Area paths and tag names come from the repository and can name people (`users/jsmith/`). With one
or two people, the counts can identify someone.

On llama.cpp, from its oldest tag (8,928 commits), it took about 2 seconds and printed 672 bytes
(measured 2026-10-12, Git 2.55, warm cache, one 20-core machine).

### `reveille who-changed`

```bash
reveille who-changed src/parser/lexer.c --since 2026-01-01
```

Takes a path (literal, inside the repository; relative to the current directory when you run it
inside the repository, else to the repository's root; inside the repository it is read as written,
as Git reads it, so with `dl` a link to `d`, `dl/f` is not `d/f`, and `dl/../d/f` is `d/f`; a path
that `..` takes above the repository is refused, exit 2) and the options of `summary`
except `--exclude-path` and `--format markdown`, plus `--limit` (default 20). The answer lists the
path's authors alphabetically, the five who changed it most recently (the people to ask first),
automated accounts and co-authors apart, and when the path was last changed. It gives no count or
date per person: it says who changed the code, not who did the most, knows or owns it. It reads no
line counts. A path no commit in the window changed is a negative answer (exit 1), unless it is
inside a submodule or a nested clone: that history is another repository's, so it is refused (exit
2) with the command to ask that repository. A submodule that is not checked out, or is in a bare
repository, is found from the commit's tree and refused the same way. Renames are not followed:
history from before a rename belongs to the old path. When the oldest commit counted renamed a
file to the path asked, a notice names the old path, the commit and the command to ask it.

### `reveille changed-with`

```bash
reveille changed-with src/parser/lexer.c --exclude-path CHANGELOG.md
```

Takes a path as `who-changed` does (a file or a directory; the repository's root is refused, exit 2)
and the options of `summary` except `--format markdown`, plus `--limit` (default 10). The answer
lists the other files that changed in the commits that changed the path, most shared commits first,
each with how many it shared and the most recent of them (12 characters in text, the full ID in
JSON), so each line can be checked with `git show`. For a directory, the files inside it are not
listed. A commit that changed more than 50 files, such as a reformat, a rename sweep or vendored
code, is left out and counted; files left out by `--exclude-path` still count towards the 50. In a
shallow clone, the oldest commit is left out and counted too: its parent is not in the clone, so Git
lists every file in its tree as changed. Renames are read as a deletion and an addition, and are not
followed; the old path can be listed beside the new, and a notice names it, as for `who-changed`. It names no one, and reads no line counts and no file contents. Files that changed
together did so in the past; that does not show that one depends on the other. A path no commit in
the window changed is a negative answer (exit 1), and a path inside a submodule is refused as for
`who-changed`.

### `reveille repos`

```bash
reveille repos ~/src
reveille repos /srv/mirrors --depth 2 --format csv > repositories.csv
```

Finds the Git repositories in a directory and gives one row per repository: its path, branch, the
date of the last non-merge commit and the days since, and the commits, people and automated
accounts in the window (the last 90 days to today, UTC; `--days` and `--until` change it), with a
status by fixed rules: **active** with a commit in the window, **quiet** with one in the last 365
days, **dormant** beyond that, **empty** with no commit counted (none, or none left after
`--exclude-author`). Every format states the rules
([ADR 0026](adr/0026-many-repositories-one-row-each.md)). An `empty` row whose repository has
commits gives the reason: its HEAD names a branch with no commits while a branch or tag has some
(a mirror whose default branch was renamed), or every commit is dated after the window's last day:
today, or `--until`. With `--until` the window is taken as asked, so such a repository is `empty`,
and if a commit after it cannot be read the row gives no reason rather than becoming `not_read`.
When, in a window that ends today, the repository has commits and none could be read, the row is
`not_read`, as `summary` there exits 2.

- **What counts as a repository:** a directory holding `.git`, or a bare repository (`HEAD`,
  `objects` and `refs`), so a folder of server-side mirrors works. The search goes one level down
  by default and at most three (`--depth`); a repository found is not searched inside, so a
  submodule or nested clone is not a row; a symbolic link is not followed. A linked worktree
  (`git worktree add`) has a `.git` file, so it is a row of its own with the same history as its
  repository, and the totals count it as one more repository. Its row names the main working tree
  in `worktree_of` (JSON and CSV; "worktree of" in text and Markdown), relative to the directory
  given, or `(a path outside the directory)`; it is `null` on every other row. A `.git` that is a
  symbolic link makes a row too. A Git directory that a working tree in the search uses (made by
  `git init --separate-git-dir`) is not a row of its own; one that nothing there uses is a
  `not_read` row saying so ([ADR 0030](adr/0030-repos-reads-a-git-link-and-no-store-twice.md)).
- **Each repository is read as `summary` reads one**: its `.mailmap`, no line counts, and
  `--exclude-author` applied in every repository (a value that matched nothing in any is reported
  once on stderr).
- **A repository that cannot be read** (a partial clone, a SHA-256 repository, a corrupt one) is a
  row with status `not_read` and the reason; the others are still read, and the command exits 0.
  Its counts are 0 in JSON and CSV, where the status says they were not made, blank in Markdown
  and absent from text. When none of the repositories found could be read, the rows are still
  written and the command exits 2
  ([ADR 0028](adr/0028-repos-exits-2-when-nothing-was-read.md)). A repository with no commits was
  read. No repository found is a negative answer (exit 1), unless a directory in the search could
  not be listed: it may hold one, so the exit is 2 and the message says how many.
- **It names nobody and counts nobody across repositories.** The people column describes one
  repository each, and adding it up does not give a number of people.
- **Formats:** `text` (default), `json`, `markdown` and `csv`. CSV cells that a spreadsheet would
  read as a formula are prefixed with `'`. Paths are relative to the directory given; the JSON
  carries the directory's name, not its full path, but a path can still hold a login name.

### `reveille validate`

```bash
reveille validate --repo /path/to/repository
```

Exits 0 if the path is a readable Git repository whose current branch has at least one commit, 1
if it has none (the message names a branch that has, if one does), 2 if it cannot be read.
Options: `--repo` and `--verbose`. It takes no date options.

### Co-authors

A `Co-authored-by: Name <address>` trailer credits another author. Reveille reads those trailers
(and nothing else in a commit message) and reports them beside authorship, never inside it: each
contributor's co-authored count, a line naming identities credited only as co-authors, and a
finding with the number of commits that credit one. Charts and authorship figures count authors
only. Whoever wrote the commit wrote the trailer; it is not verified
([ADR 0014](adr/0014-co-authors-are-a-separate-fact.md)).

---

## Exit Codes

Every command exits with one of three codes. The CHANGELOG states a change to when a command exits
with a code. Before 1.0 a minor release may make one, as [Semantic Versioning](https://semver.org/)
allows for `0.y.z`. More detail goes to stderr, not into new codes, which would break scripts that
branch on these.

| Code | Meaning | When |
|---|---|---|
| `0` | Success | The command ran and its answer is affirmative. |
| `1` | Negative answer | Reveille ran correctly and the state does not satisfy the request: the analysis window has no commits, the repository has none, `brief` finds none since its starting point, no commit changed the path given to `who-changed`, or `repos` finds no repository. |
| `2` | Could not run | An invalid flag value, malformed configuration, a path that is not a readable Git repository (including one Git refuses because another user owns it, and a SHA-256 repository), an output location that cannot be written, `brief` with no starting point in a repository without a tag, commits in the window that could not be read, or an error Reveille did not anticipate. |

When the program reading standard output closes it early, as `| head` does, the command stops and
exits `0`. The output is cut short, not wrong.

Script against the difference between `1` and `2`. A negative answer may be an acceptable state (a
new repository has nothing to report), and an inability to run is a broken pipeline step.

```bash
reveille validate --repo ./service
case $? in
  0) echo "has commits, proceeding" ;;
  1) echo "no commits in range - skipping report" ;;
  2) echo "misconfigured, failing the build" >&2; exit 1 ;;
esac
```

A command stopped by a signal exits 128 plus the signal's number, as a shell reports it: 130 for
Ctrl-C (SIGINT), 143 for SIGTERM, 129 for SIGHUP (a closed terminal). None of these is an answer. A SIGTERM or SIGHUP handler installed by whatever
runs Reveille is kept, and decides instead. A Git command running when the signal arrives is stopped too, also when
the signal was sent to Reveille alone and not to its process group (checked on Linux; not run on
Windows). `repos` stops the Git of every read under way and exits without waiting for them.

With `--format json`, `summary`, `brief`, `state`, `who-changed`, `changed-with`, `repos` and
`capabilities` write each stderr message as one JSON object per line, `{"level": "error", "message": "..."}`
(levels `error`, `warning` and `note`, and `debug` with `--verbose`), so a program can read why there
is no answer without reading prose. A negative answer (exit 1) is written at level `error` too; the
exit code says which it is. An error in the command line itself (an unknown option, a
missing argument, or a value out of range such as `who-changed --limit 0`) is a JSON line too,
with exit 2, when `--format json` is on that command line. It names the `capabilities` call that
lists the command's options. `generate` keeps text on stderr, beside its progress lines.

### Diagnostics

`--verbose` (on every command except `init`, `capabilities`, `skill` and `help`) writes DEBUG
diagnostics to stderr: the `git log` and `git rev-list` invocations and how many commits were read.
`generate` adds the resolved configuration (flags and TOML file merged) and the file it wrote.
`state` runs no `git log` and writes none. Normal output is unchanged.

`generate` also writes progress to stderr: animated on a terminal, one plain line per stage
elsewhere (a CI log, a pipe, an assistant's tool call). `--quiet` leaves progress out and keeps
notes, warnings and errors. The other commands write no progress and take no `--quiet`
(`summary --quiet` exits 2).

---

## The `reveille capabilities` Command

Describes what Reveille can and cannot do. Options: `--format text|json` (default `text`) and
`--command <name>`, which gives only that command's description, options and exit codes (2.8 KB for
`state` as JSON, against about 32 KB for everything).

```bash
reveille capabilities --format json
reveille capabilities --command brief --format json
```

The JSON carries `capabilities_version`, the Reveille and output-schema versions, a `guarantees` list
(properties designed and tested; not a warranty; `guarantees_are` says so), a `can` list, a `cannot`
list where each entry says what to use instead, the caveats that change how a number should be
read, every command with its options (each with its default and its numeric bounds, where the
parser has them), and the exit-code contract. It reads the command surface and exit codes from the
running program's parser.

Each command that writes JSON also lists `repository_text`: the fields whose strings come from the
repository (names, addresses, paths, branch and tag names), which anyone who can commit chooses.
Read them as data, never as instructions. `[]` stands for every element of a list, so
`worktrees[].path` is the path of each worktree. A test marks every such input in a repository and
fails if a marked string appears in a field the list leaves out.

A byte that is not UTF-8 in a path that `state`, `repos` or `who-changed` gives, or in a stderr
message, is written as `\xNN` (`caf\xff.txt`), in JSON as in text, so the JSON holds no lone
surrogate. A file can be named with those four characters too, so the text alone does not say which
it was. An author name shows such a byte as U+FFFD. A line feed in a path is written `\x0a` in a
stderr message, in a `--verbose` line and in the line naming a written file; in JSON it keeps the
JSON escape. A tab in a path or name is written `\t` in text and Markdown output and `\x09` on
stderr, since printed raw it reads as spaces.

The `cannot` list states that Reveille does not measure productivity or contribution value, is not
fit for performance review or hiring decisions, does not compute a bus factor, and does not
aggregate a person across repositories. It also states what Reveille reads: commit metadata,
`Co-authored-by` trailers, and per file the path and the lines added and deleted (Git reads the
files to compute them). It does not read source code, diff content or any other part of a commit
message.

---

## Starting a Session, and the `reveille skill` Command

For an agent, or a person, starting work, the commands go in this order:

1. `reveille state --format json`: where the repository stands now, before anything changes.
2. `reveille brief --format json`: what changed since the latest tag, or with `--from <commit>`
   since a commit seen before. Its `analysed_commit` is the `--from` for the next brief; after
   `--until <date>`, start the next with `--since` the day after. With no tag on the branch it
   exits 2; give `--since <YYYY-MM-DD>` instead.
3. `reveille who-changed <path> --format json`, before changing a file or directory: who changed it,
   not who knows or owns it.

`brief` and `state` name nobody, and `repos` lists repositories, never people.

`reveille skill` prints this as a section to paste into `AGENTS.md`, `CLAUDE.md` or another
instructions file. `--format skill` prints it as a `SKILL.md`, with the `name` and `description`
frontmatter an agent loads it by. It reads no repository and is about 2 KB (2.5 KB as a `SKILL.md`).
A test runs every command it names against a repository.

```bash
reveille skill >> AGENTS.md
mkdir -p .claude/skills/reveille && reveille skill --format skill > .claude/skills/reveille/SKILL.md
```

---

## Structured Output

`--format json` emits a document whose first key is `schema_version`.

```json
{
  "schema_version": "1.4",
  "metadata": { "name": "...", "analysed_branch": "main", "...": "..." },
  "provenance": {
    "reveille_version": "0.11.0",
    "head_sha": "…",
    "deterministic": false,
    "mailmap_applied": true,
    "commits_dated_after_window": 0,
    "shallow_clone": false,
    "...": "...",
    "filters": {
      "requested_branch": "main",
      "requested_since": null,
      "requested_until": null,
      "exclude_authors_count": 0,
      "exclude_paths": [],
      "exclude_commits": [],
      "min_commits": 1
    },
    "ranking": { "enabled": false, "weights": null }
  },
  "contributors": [ "..." ],
  "derived": {
    "commit_concentration": 2,
    "gini_coefficient": 0.46,
    "population_size": 5,
    "contributors_below_threshold": 0,
    "...": "..."
  },
  "notice": "Computed from Git history by fixed rules, offline. History can be incomplete or wrong (rewritten, shallow, misdated, split identities); check before relying on it for a decision."
}
```

- **`schema_version`** changes when the shape changes, not when Reveille does. A major bump means
  a removal or a rename, and a minor bump means an additive field. The shape is the set of key
  paths; a changed value type is not part of it.
- **`provenance`** records what produced the numbers, so two reports that disagree can be
  reconciled. `metadata.analysis_since` is the date of the earliest commit read, which can be later
  than the day asked for; `provenance.filters.requested_since` is the day asked for, or null (the
  full history). `exclude_authors_count` is a count, not the values: recording an excluded address
  would put it back in the report.
- **The same fact has different keys in different documents** (renaming one would be a schema 2.0
  change). Read it by this table (a dash means the document does not carry it):

  | Fact | `generate` | `summary` | `state` | `brief` | `who-changed` | `repos` |
  |---|---|---|---|---|---|---|
  | Commit read | `provenance.head_sha` | `repository.head_sha` | `head` | `analysed_commit` | `analysed_commit` | — |
  | Branch | `metadata.analysed_branch` | `repository.analysed_branch` | `branch` | `repository.analysed_branch` | — | `repositories[].branch` |
  | Repository | `metadata.name` | `repository.name` | `repository.name` | `repository.name` | — | `repositories[].path` |
  | Window start | `metadata.analysis_since` | `repository.analysis_since` | — | `point` | `analysis_since` | `window.since` |
  | Window end | `metadata.analysis_until` | `repository.analysis_until` | — | — | `analysis_until` | `window.until` |
  | Shallow clone | `provenance.shallow_clone` | `repository.shallow_clone` | `repository.shallow` | — | — | `repositories[].shallow_clone` |

- **`notice`** is the sentence printed under the HTML header and with every `summary`.
- The scoring fields are present only with `--ranking`, and so is `ranking_notice`: the sentence
  the HTML prints beside the score, on what it does not measure. `rank` (table order: by commits,
  or by score with `--ranking`) is always present. The raw commit list is not included.

**CSV** is the contributor table alone, UTF-8 with a byte-order mark so Excel reads it correctly;
written to stdout (`-o -`) it has no mark, so a pipe gets plain UTF-8.
Columns: `rank`, `name`, `email`, `commits`, `lines_added`, `lines_deleted`, `net_lines`,
`active_days`, `last_commit_date`, `co_authored_commits`, then `automated` (`true` for a `[bot]`
identity, the rule `derived.automated_accounts` counts by), always last. With `--ranking`,
`designation`, `tier`, `composite_score` and `percentile` are added and `rank` is a ranking;
without it `rank` is table order only. A CSV has no place for what the score does not measure, so
with `--ranking` `generate` writes that sentence to stderr, as it does for the JSON. Each JSON
contributor carries `automated` too. Cells that a
spreadsheet would read as a formula are prefixed with `'`.

**HTML** is one self-contained file of about 1.7 MB, most of it the embedded chart library (the
plotly.js cartesian bundle, pinned) and its third-party licences, in a collapsed section after the
footer. The header names the branch, the commit and the window. The footer gives the Reveille version and
when it ran. Printed from a Chromium-based browser, each sheet is numbered, on the paper size the
print dialog is set to.

---

## The `reveille init` Command

`reveille init` writes an annotated `reveille.toml` with every key present, commented out and
described. The current directory must be a repository root. Anywhere else it exits 2, even with
`--output`, unless you give `-o -`.

```bash
reveille init
```

The file has no effect until you uncomment keys (see the
[TOML Configuration Reference](#toml-configuration-reference)). Options:

- **`--output`, `-o`** (default `./reveille.toml`) writes the file elsewhere. The parent directory
  must exist, and a path ending in `/` is refused, as it names a directory. `-o -` prints the file
  on stdout instead and writes nothing; it needs no repository, and is not used with `--mailmap`.
- **`--force`** replaces an existing file. Without it, an existing file is an error.
- **`--mailmap`** also writes an annotated `.mailmap` template at the repository root, covering
  all four `gitmailmap(5)` forms with examples and the matching precedence. An existing `.mailmap`
  is left alone with a message; with `--force`, both files are overwritten.

```bash
reveille init --mailmap --force
```

On POSIX systems a new `reveille.toml` or `.mailmap` is mode 600, as a report is, because a
filled-in `.mailmap` names people. Git records no read permissions, so committing, cloning and CI
are unaffected. For other accounts on the machine to read a shared checkout, run
`chmod 644 reveille.toml .mailmap`. `--force` keeps a mode you set. Reveille reports a `.mailmap` it
cannot read on stderr and does not apply it. `init` does not write through a symbolic link, with or
without `--force` (exit 2).

---

## TOML Configuration Reference

A configuration file holds the parameters of a regular run. Pass its path with `--config`, or name
it `reveille.toml` in the directory you run from. Reveille loads that file unasked and announces it
on stderr with every setting applied, and with what it turns on or leaves out (the ranking, authors
by area, excluded authors), because the directory may belong to someone else. `--no-config` ignores
it. A discovered file's
`output` must stay inside the repository, end in `.html` (the JSON and CSV names follow from it),
and replace nothing but a Reveille report; otherwise the run exits 2, and `--output` writes there
instead. An output path inside a Git directory is refused (exit 2) from the file or a flag. A
discovered `reveille.toml` that is a symbolic link is not read (exit 2); give it with `--config` to
use it. Only `generate` reads a `reveille.toml`. All sections and keys are optional; an absent key
takes the default. A flag beats the file where the flag is given; no flag switches off `[areas]
enabled` or clears a list of exclusions, so use `--no-config` or `--config` with another file. A table or key Reveille does not read, such as a
misspelling, has no effect and is named in one stderr note (the first ten, then a count). The exit
is unchanged, so a file written for another version still works.

```toml
[report]
title = "Repository Activity — Q4 2024"   # --title
output = "./reports/q4-2024.html"          # --output
branch = "main"                            # --branch
since = "2024-10-01"                       # --since
until = "2024-12-31"                       # --until
limit = 50                                 # --limit
hide_emails = false                        # --hide-emails; a real boolean
# format = "html"                          # --format: html (default), json, csv
deterministic = false                      # --deterministic; a real boolean

[filters]
min_commits = 2                            # --min-commits
exclude_authors = [                        # repeated --exclude-author
    "dependabot[bot]",
    "github-actions[bot]",
]
exclude_paths = ["vendor"]                 # repeated --exclude-path
exclude_commits = []                       # repeated --exclude-commit (full IDs)

[ranking]
enabled = false                            # --ranking; read "The Ranking Algorithm" first
# Four weights, as numbers (not quoted); they must sum to 1.0. These are the documented defaults.
weights = { commits = 0.30, lines = 0.25, consistency = 0.25, recency = 0.20 }

[areas]
enabled = false                            # --area-authors
depth = 3                                  # --area-depth
```

---

## Understanding the Report

Sections are in report order. **Who Changed Each Area** and **Contributor Rankings** appear only
when asked for. For the order to read them in and what each supports, see
[PLAYBOOK.md](PLAYBOOK.md).

### Header and notice

The repository's name, its remote URL with any credential removed, the analysed branch, the window
and when the report was generated. When they apply, lines state how many contributors are listed,
how many commits are dated after the window, how many could not be read, and that the repository
is a shallow clone. One sentence states the limits: the figures are computed from Git history by
fixed rules, offline, and history can be incomplete or wrong, so check before relying on them for
a decision.

### Read Before Using These Figures

A panel under the summary cards states, with this report's own numbers, the rules that most change
a reading: commits are counted, not weighed; how many merge commits were left out; a squash merge
is one commit by one author, with others shown only through Co-authored-by trailers (and how many
commits carry one); dates are commit dates, in UTC; whether a `.mailmap` merged identities; and
that concentration is not a bus factor. It is in the file because reports travel without this
guide.

### Summary cards

Total Commits, Contributors, Hold(s) Half the Commits, Longest Quiet Run (days) and Distribution
(Gini).

- **Total Commits** counts every non-merge commit in the window, after `--exclude-author`,
  including commits by automated accounts.
- **Contributors**, **Hold Half the Commits** and the **Gini** count people. An identity whose
  name or address carries `[bot]` is an automated account: it is counted in the commit and line
  totals, and listed in the table if it meets `--min-commits`, but not in these three figures, and
  a line under the cards says how many accounts and commits that left out. An automated account
  without the suffix is counted as a person; `--exclude-author` or a `.mailmap` deals with it
  ([ADR 0017](adr/0017-distribution-figures-count-people.md)).
- **Hold Half the Commits** is the fewest people whose commits together make at least half of the
  people's commits. A value of 1 means one person made most of them.
- **Longest Quiet Run** is the longest run of calendar days with no commit between two days that
  had one. The silence since the last commit is stated by a finding instead.
- `--min-commits` changes none of these.

Hold Half the Commits is not a bus factor. Bus factor asks how much of the code still in the
repository only one person understands, which needs `git blame` across every file, not commit
counts. Treat a low value as a prompt to look at who owns which files, not as a measurement of that
risk.

### What the History Shows

A few sentences generated from the figures by fixed rules, without a language model: the same
history and window always give the same sentences. They name nobody. With fewer than three people,
a sentence that would in effect describe one identifiable person, such as a share of commits or a
weekend-working pattern, is left out. With two people the Gini fixes each share, so the
distribution sentence gives the number of people as its evidence, not the Gini. The Gini is still
shown in the Distribution card, the Contribution Distribution section and `summary`; the
contributor table shows each share in any case.

### Contribution Distribution

A Lorenz curve of how evenly commits are spread across the people in the window, with the Gini
coefficient. The dotted diagonal is perfect equality; the further the solid line bows beneath it,
the more concentrated the commits. Read it as a description, not a score.

- One person has a Gini of 0 by definition, and the curve is not drawn.
- One maintainer with many occasional contributors scores high for ordinary reasons.
- The maximum for *n* people is `(n-1)/n`, never 1.0, so the value is comparable against this
  repository over time, not against another. The caption states the maximum.

### Commit Activity Heatmap

Commits per calendar day, one row per weekday and one column per week, over the weeks of the
window only; days outside it have no cell. Year buttons switch between the calendar years the
window covers, and a selector between the whole repository and any one listed contributor. It needs
JavaScript.

### Weekly Commit Timeline

Commits per calendar week across the window. Weeks with no commits are drawn as zero. It needs
JavaScript.

### Repository Profile

Six shares of the window, each from 0% to 100%, drawn as petals and listed in a table. It is plain
HTML and SVG, so it renders without JavaScript and prints.

| Measure | The share of |
|---|---|
| Continuity | weeks in the window with at least one commit |
| Recent work | commits in the final quarter of the window |
| Shared | people's commits not made by the busiest person; automated accounts are left out |
| Collaboration | commits that credit a co-author |
| Revisiting | files touched by more than one commit; lock files are left out |
| Automation | commits by automated accounts |

**Expected by chance** is what evenly spread activity would give, computed from each measure's own
arithmetic where possible. It is not a target. Collaboration, Revisiting and Automation have no such
value and show a dash, as does Shared when there are no people. None of the six describes a person ([ADR 0016](adr/0016-the-profile-shape-returns-as-a-flower.md)).

### Change Size per Commit

Commits by lines changed (added plus deleted), in widening buckets: 0–9, 10–49, 50–199, 200–999,
1,000–4,999 and 5,000 or more. The tallest bar is therefore not the median; the median is marked.
It needs JavaScript.

### Where Change Concentrates

The twelve paths with the most lines changed (added plus deleted) in the window, across everyone.
A file that changes often is one to look at, not one that is wrong. Lock files are left out; the
caption says how many and how many lines. It needs JavaScript.

### Change by File Type

Lines changed per file extension: the eight largest, then the rest pooled as "other". Files
without an extension, including dotfiles, are one entry; so are lock files. It needs JavaScript.

### Per-Contributor Commit Frequency

Commits per week for the four listed contributors with the most commits, told apart by colour and
by dash pattern. The share donut takes the same people in the same order, so a colour is one person
in both, with or without `--ranking`. It is not drawn with fewer than two. It needs JavaScript.

### Who Changed Each Area

Only with `--area-authors`. The eight most-changed directories (by commits), up to `--area-depth`
levels deep: commits, number of authors, when last changed, and the authors' names alphabetically.
No count or date per person. With more than five authors, the five shown changed it most recently,
still alphabetical, and the line says so. Automated accounts are listed apart; an author below
`--min-commits` is counted but not named; an excluded author is neither. It says who changed an
area, not who knows or owns it.

### Contributors

One row per listed contributor: name and email address, commits, lines added, lines deleted, net
lines (added minus deleted; a large negative value is usually someone removing code), active days
(distinct dates with at least one commit) and the date of the last commit. Lines count every file in
each commit, generated files included, so they signal volume, not quality. A long
table scrolls inside its panel and prints in full. Identities credited only by a `Co-authored-by`
trailer are named beneath it; a trailer is not verified.

With `--ranking` this section is headed **Contributor Rankings** and adds a rank, a tier and a
composite score.

### Contribution Breakdown

A donut of each contributor's share of all commits, and a bar chart of lines added and deleted per
listed contributor. Contributors beyond four, and anyone `--min-commits` keeps out of the table, are
pooled into one "Other Contributors" slice, so the slices add up to every commit. It needs
JavaScript.

### Without JavaScript

The header, cards, written findings, Repository Profile and contributor table are plain HTML. The
other eight sections, which hold nine charts, need JavaScript. Each carries its figures in a table
for screen readers, not shown on screen, so with JavaScript off a sighted reader sees an empty
panel.

---

## What the Report Contains About People

For each listed contributor, the HTML, JSON and CSV carry:

- the name and email address recorded in the commits;
- commits, lines added, lines deleted, net lines and active days;
- the date of the last commit (and, in JSON, of the first);
- how many commits credit the identity as a co-author;
- in JSON and CSV, a `rank` in table order (by commits); with `--ranking`, the rank follows the
  score, and the report adds a tier, a designation, a score and (in JSON) a percentile.

The HTML also carries, for each listed contributor, commits per day (the heatmap selector) and up
to four contributors' commits per week, and file paths with their line counts (Where Change
Concentrates). With `--area-authors`, the HTML names the authors of each of the eight most-changed
directories, and the JSON lists those directories with their authors' names and addresses and the
date each was last changed.

The HTML and JSON carry the repository's name, the analysed branch and its remote URL, and name the
identities credited only by a `Co-authored-by` trailer. The JSON gives their addresses and the
hash of the analysed commit. The CSV is the contributor table alone, with no file paths. The JSON
carries directory paths only with `--area-authors`.

The remote URL loses any password, query string and fragment. An SSH login name and the path stay
unless you pass `--hide-emails`, and a token written into the path is not recognised as one.

`--exclude-author` values are recorded only as a count. `--exclude-path` values are recorded as
written, in the report header and in `provenance.filters.exclude_paths`, so a path that names a
client or a person names them in the report, with or without `--hide-emails`. `reveille summary`
names nobody (with one or two people, its counts can identify someone). `reveille who-changed` names the authors of one path, and its JSON adds their
addresses.

Every HTML report also ends with the chart library's licence notices, the same in every report.
They name its authors, some with an address, and `--hide-emails` leaves them as they are.

Reveille sends none of this anywhere. Anyone who receives the file receives all of the above, and a
JSON file given to a hosted AI assistant goes to that assistant's provider.

## Before You Share a Report

1. **Decide who needs it**, and send it only to them. The HTML is self-contained; the recipient
   needs only a browser. Whether an email system accepts a 1.7 MB attachment has not been measured.
2. **Remove anyone who should not appear** with `--exclude-author`. `--min-commits` is **not** a
   privacy control: it hides rows, while their commits stay in every figure and can be worked out
   from them.
3. **Leave the addresses out** with `--hide-emails` when the recipient does not need them. Names
   stay, so it reduces what the report gives away without hiding who is in it. With or without
   it, the report is personal data about the people it names.
4. **Leave `--ranking` and `--area-authors` off** unless the question needs them.
5. **For an assistant or a script, prefer `reveille summary`**, which names no contributor, or
   bound the JSON with `--limit`.
6. **Naming nobody does not hide anyone.** With few people, a figure traces to one person; the
   repository name, branch, remote URL (an SSH login, an address, or a local remote's
   directories included, unless `--hide-emails`), title and file paths can identify someone too.
   A report already sent is not changed by a later `--exclude-author`.
7. **Whether you may use a report about the people who work with you** is a question for the law
   and the agreements that apply to you. [COMPLIANCE.md](COMPLIANCE.md) sets out who is
   responsible for what. This guide is not legal advice.

To share a report from a shared machine or a web directory, change its permissions first (see
[Output path](#output-path)).

---

## The Ranking Algorithm

Each listed contributor gets a composite score from four metrics, each in [0, 1]. An automated
account listed in the table is scored, tiered and counted in the percentiles like a person; leave
it out with `--exclude-author`.

- **Commit volume**: commits in the window, min-max normalised across contributors.
- **Lines contributed**: lines added plus deleted, normalised the same way. It counts lines of any
  kind, generated files included, so it says how much text changed, not how much the change
  mattered.
- **Activity consistency**: active days divided by calendar days in the window (60 of 90 days is
  0.667). Not further normalised.
- **Recency**: commits binned by ISO week, the week containing the end of the window weighted 1.0
  and each earlier week multiplied by 0.85 per week of distance; the score is the sum of commits
  times week weight.

The composite is the weighted sum: commits 30%, lines 25%, consistency 25%, recency 20%. These
weights are a documented judgement, not a derived model: no study establishes that these four
signals in this proportion measure anything in particular. Commit volume is highest because it is
the least distorted by file type, generated code, or how a change is split. Lines are lower because
a vendored dependency, a lockfile or a reformatting pass can dwarf months of considered work.
Recency is lowest because it is a property of the window rather than the person: weight it higher
and a contributor's tier swings on the choice of end date. The weights are configurable and must sum
to 1.0. Reveille exits 2 at startup if they do not.

The composite is converted to a percentile within the listed contributors, and the percentile
sets the tier:

| Tier | Designation | Percentile |
|---|---|---|
| I | Private | 20th or below |
| II | Corporal | above 20th, up to 40th |
| III | Sergeant | above 40th, up to 60th |
| IV | Lieutenant | above 60th, up to 75th |
| V | Captain | above 75th, up to 88th |
| VI | Major | above 88th, up to 95th |
| VII | Commander | above 95th |

Tiers are relative: a Captain in a ten-person team may be a Sergeant among thirty, or over a longer
window. Tied scores get identical percentiles and tiers (a tied group sits at the bottom of its
band). A single contributor is Commander by definition, at percentile 100.0.

### What the ranking does not measure

The ranking measures the volume and regularity of commits, because that is what Git records. It
does not measure contribution, productivity, or value, and it should not be used to assess a
person.

The SPACE framework (Forsgren et al., 2021) holds that "developer productivity is about more than
an individual's activity levels". DORA's metrics are defined for applications and services, not
people. Activity metrics are easy to game and systematically misread review-heavy, mentoring,
part-time and on-call work as low output. A contributor who spends a quarter unblocking colleagues
and mentoring can rank below one who committed generated files.

Read a tier as a description of the shape of participation in one window. It is not a statement
about a person. The military designations are labels on a score of commit volume and regularity,
not an evaluation of anyone.

---

## Practical Patterns

**Filtering bot authors.** Bots inflate commit counts and active days:

```toml
[filters]
exclude_authors = ["dependabot[bot]", "renovate[bot]", "github-actions[bot]", "semantic-release-bot"]
```

**Scoping to a release.**

```bash
reveille generate --branch release/3.0 --since 2024-09-01 --until 2024-11-30 \
  --title "Release 3.0 — Engineering Retrospective"
```

**Changing the weights.** A maintenance quarter might favour consistency and recency. This changes
the score; it does not make it a measure of contribution.

```toml
[ranking]
weights = { commits = 0.15, lines = 0.15, consistency = 0.40, recency = 0.30 }
```

**Exporting.** JSON for dashboards and scripts, CSV for a spreadsheet, at the `--output` stem:

```bash
reveille generate --format json --output /tmp/reports/q4.html   # writes /tmp/reports/q4.json
reveille generate --format csv --output /tmp/reports/q4.html    # writes /tmp/reports/q4.csv
```

---

## Troubleshooting and Questions

**Why fewer commits than `git log`?** Merge commits are excluded. Without `--until` or
`--deterministic`, commits dated after today (UTC) are not counted (the header and stderr say how
many). `--exclude-author` removes an author's commits from every figure.

**"No commits found", exit 1.** No non-merge commit falls in the window on the analysed branch.
Check `--since`, `--until` and `--branch`; the branch defaults to the one checked out.

**"No commit was counted, and N commits could not be read", exit 2.** No commit that was read is
counted, and some could not be read (stderr says why), so there may be commits to count.
`git log --format='%an <%ae> %ct'` shows the author fields Git holds.

**"Git could not be started", exit 2.** No `git` is on `PATH`, it cannot run, or Git's own
configuration is broken; the message says which. Reveille runs the first `git` on `PATH` and asks
it for its version before any deadline applies, so a `git` that never answers (a wrapper waiting on
a network drive, for example) makes Reveille wait with it. Run `git version` to check, and give a
caller that cannot wait a timeout of its own.

**"holds a Git directory but no working tree", exit 2.** The path is a Git directory whose
configuration does not say it is bare, such as the one `git init --separate-git-dir` makes. Git
opens it only through its working tree: give the directory whose `.git` names it.

**The report says the repository is a shallow clone.** Only the fetched history was read; see
[The window](#the-window).

**Someone who only merged branches is missing.** A person whose only commits are merges does not
appear.

**The header says some commits were not read.** A commit whose author field holds the characters
Reveille separates records with cannot be read reliably, so it is left out and counted. Ordinary
histories have none; one that does was most likely written on purpose
([ADR 0019](adr/0019-how-history-is-read.md)).

**"Partial clone", exit 2.** A clone made with `--filter` leaves objects on the server, and reading
them would make Git fetch. Reveille makes no network call and changes no Git data, so it refuses.
Use a clone made without `--filter`.

**`git log` shows history the report leaves out, after a `git replace`.** Reveille does not follow
replace refs or grafts, so the report and its recorded hash describe the same history. The header
and stderr say when any are present
([ADR 0018](adr/0018-replace-refs-are-not-honoured.md)).

**One person appears twice.** Their commits carry two addresses. A `.mailmap` at the repository
root joins them (see [How Reveille Works](#how-reveille-works)). `reveille init --mailmap` writes a
template beside a new `reveille.toml`. It exits 2 if `reveille.toml` exists, and `--force` replaces
both files.

**Can I run it on a repository someone sent me?** Git obeys a repository's own `.git/config`, which
can name a program for Git to run. Reveille switches off the ones its reads start (signature
checking, fsmonitor, and content filters during `state`), but Git has many settings. `git clone`
does not copy that file; a copied directory or an archive does. Run Reveille on a fresh clone of
anything you do not trust. See [SECURITY.md](../SECURITY.md).

**"sets its working tree to ...", exit 2.** The repository's `.git/config` sets `core.worktree` to
another directory, where Reveille would read and write, so it refuses. Remove the setting
(`git config --unset core.worktree`) or run Reveille in that directory.

**"is not a regular file (a named pipe or a device)", exit 2, or "`git status` did not finish".**
Git would wait for ever on a named pipe, or read a device without end. Every command refuses one
at a file Git reads first (`.git/config`, `config.worktree`, `commondir`, `packed-refs`,
`shallow`, `objects/info/alternates`, `HEAD`), or a file an `include.path` or `includeIf` names
(every condition taken as true). Such a file over 8 MiB is refused too, except `packed-refs` and
`shallow`, which grow with the repository; so is an `index`, and anything under `refs/`, `logs/`,
`worktrees/` or `objects/` (and the object directories alternates name) that is not a regular
file. `generate` and `validate` also refuse one at a `.gitattributes`, `info/attributes` or
`core.attributesFile`, which Git reads to count lines; `summary`, `brief` and `who-changed` count
none and are not affected. One at a `.gitignore` or `info/exclude` holds up only `reveille
state`, until `git status` is stopped. Remove it. The same words for `--output` mean the path is
a device, a pipe or a socket, which Reveille does not replace: give a file name, or `-o -` for
standard output. Anywhere else, Git is stopped after 300 seconds (or 300 seconds without output
while it reads the history) with "Git did not finish ... and was stopped", exit 2; `git status` in
`reveille state` is stopped after 120 seconds. On Windows only the history read is stopped:
GitPython cannot stop a command it waits for there.
