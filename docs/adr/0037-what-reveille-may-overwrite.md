# 0037 — What Reveille may overwrite

**Status:** Accepted (2026-12-24). Proposed 2026-12-23.

## Context

`generate` writes a file, and by default into the working tree of the repository it reads
(`reveille-report.html`). The path can come from three places: `--output`, typed by the person
running it; the default; or `output` in a `reveille.toml` that Reveille found by itself, which
may have come with a cloned repository. A path from a file someone else wrote must not be able
to replace the person's own files, and no path may reach Git's own files. These rules grew in
code and tests without a record.

## Decision

- **`--output` given on the command line replaces what is there**, if it is a regular file or
  does not exist: the person named it.
- **The default path replaces only an earlier report.** A file there that does not begin as a
  Reveille report of that format (HTML, JSON or CSV) is left alone, exit 2, and the message gives
  the `--output` that would replace it.
- **A path from a discovered `reveille.toml`** must end in `.html`, must resolve inside the
  repository, and replaces only an earlier report.
- **Never written, whatever the source:** a path inside a Git directory (a `.git` part, or one
  that resolves into this repository's Git directories), a symbolic link (the write would land on
  its target), and a directory, device, named pipe or socket. Each exits 2.
- **`--output -`** writes to stdout and touches no file.

## Consequences

- `--output README.md` replaces the README. The person typed it; Reveille does not second-guess
  a path given on the command line beyond the Git directory and link rules.
- A file at `reveille-report.html` that is not a report is not replaced by the default; an
  earlier report there is, including one a person edited without changing its first lines.
- A symbolic link at the output path is refused even when its target is harmless; remove the link
  or choose another path.

**Confirmation:** in `test_default_output_cannot_replace_files.py`,
`test_the_default_path_does_not_replace_a_file_that_is_not_a_report` fails if the default path
replaces another file, `test_a_path_given_in_full_replaces_the_file` if `--output` stops replacing
one, and `test_a_link_given_as_the_output_is_not_written_through` if a link is written through;
`test_config_output_cannot_replace_files.py` and `test_discovered_config_output_outside.py` fail if
a discovered configuration's path replaces a file or leaves the repository, and
`test_worktree_inside_a_git_directory.py` if a path inside a Git directory is written.
