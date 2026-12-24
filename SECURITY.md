# Security Policy

## Supported Versions

Only the current stable release receives security fixes.

| Version  | Supported |
|----------|-----------|
| 0.11.x   | Yes       |
| < 0.11.0 | No        |

## Reporting a Vulnerability

Do not open a public GitHub issue for security vulnerabilities.

Use GitHub's private vulnerability reporting:
[Report a vulnerability](https://github.com/varaprasadchilakanti/reveille/security/advisories/new)

Include a description and its impact, steps to reproduce, and the Reveille and Python versions.

Reveille has one maintainer and no on-call rota. A report gets a first
reply within 14 days.

## Vulnerabilities in Dependencies

The runtime dependencies are declared as version ranges: Typer `>=0.18,<0.30`, GitPython
`^3.2.1`, Jinja2 `^3.1.6`, Plotly `>=7.0,<8.0` and Pydantic `^2.4`. When a dependency publishes a
fix inside its range, upgrading that package in the environment Reveille is installed in applies
it, with no new Reveille release. When the fix lies outside the range, or the floor admits a
vulnerable version, a patch release of the supported version changes the range, and the
CHANGELOG names the advisory under Security.

The plotly.js 4.1.1 bundle in `src/reveille/vendor/` is not in `poetry.lock`, so Dependabot and the
osv-scanner job do not cover it. A vulnerability in it is fixed by replacing the bundle in a patch
release.

## Regulatory status

Reveille is supplied free of charge by one individual, outside any commercial activity. This process is voluntary. A product that builds Reveille in and is supplied commercially should report vulnerabilities in Reveille here; the product's own obligations stay with its supplier. See docs/COMPLIANCE.md.

## Release Integrity

Reveille is published to PyPI only by the tagged `Publish` workflow in this repository. There are
no stored PyPI credentials: the workflow authenticates as a
[Trusted Publisher](https://docs.pypi.org/trusted-publishers/) over OIDC, and the token is minted
per run and scoped to this project.

The packages are built in a separate job that cannot obtain that token, and the build stops if
the tag does not name the version in `pyproject.toml`. The publishing job only downloads the
built files and uploads them.

Every GitHub Action is pinned to an immutable commit SHA, with a comment naming the version it
resolves to. A test asserts both, so an action reintroduced by a mutable tag fails CI.

### Attestations

Distributions published from v0.7.0 onward carry
[PEP 740](https://peps.python.org/pep-0740/) digital attestations, which
`pypa/gh-action-pypi-publish` (pinned at v1.14.3) generates by default.

An attestation binds a distribution file's hash to the identity that published it. A checksum
shows whether a file was altered; an attestation also shows whether it came from this
repository's release workflow.

To verify a distribution against this repository:

```console
$ pip install pypi-attestations
$ pypi-attestations verify pypi \
    --repository https://github.com/varaprasadchilakanti/reveille \
    <direct URL of the file on files.pythonhosted.org>
```

The command downloads the file and its provenance through PyPI's Integrity API and checks that the
Trusted Publisher identity matches the repository given. The `pypi-attestations` CLI describes
itself as experimental and not a stable interface; the attestations are a published standard.

### Software Bill of Materials

Each tagged release generates a [CycloneDX](https://cyclonedx.org/) 1.6 SBOM in JSON, covering the
runtime dependency graph resolved from `poetry.lock`. Development and test dependencies are
excluded: they describe how Reveille is built, not what an installation contains. Before it is
attested, the release checks that the SBOM lists exactly the runtime packages in `poetry.lock`,
by name and version, including those installed on one platform only. When it does not, the SBOM
job fails and the GitHub Release is not drafted; publishing to PyPI does not wait for it.

The SBOM is produced by a job independent of publishing, so a failure to generate one cannot
withhold a release. It is uploaded as the `sbom` artifact of the workflow run and attached to the
GitHub Release with its Sigstore attestation bundle (`<sbom filename>.sigstore.json`). The bundle
is the attestation the workflow also writes to GitHub's attestation store, so the SBOM can be
verified from the two files alone:

```console
$ gh attestation verify reveille-X.Y.Z-sbom.cdx.json \
    --bundle reveille-X.Y.Z-sbom.cdx.json.sigstore.json \
    --repo varaprasadchilakanti/reveille \
    --predicate-type https://cyclonedx.org/bom
```

`--predicate-type` is required: the flag defaults to SLSA provenance, and this attestation is a
CycloneDX one.

Releases from v0.8.1 and earlier carry no such bundle; their attestation is in the attestation
store, reachable with the same command minus `--bundle`.

The workflow drafts the Release with both files attached; it is a draft because a published
release accepts no assets once release immutability is enabled. **v0.8.0 has no SBOM attached to
its Release**, because the attesting step failed on a glob it could not expand; its `sbom`
workflow artifact and regeneration both work. Regenerate from a checkout at any tag:

```console
$ make sbom
```

The output is byte-reproducible for a given `poetry.lock` and generator, so it can be compared
directly against a published one. The SBOM names the version of the library that wrote it, so the
generator must match too: `make sbom` and the release job both install it from
`.github/requirements/sbom.txt`, pinned by version and hash. Releases up to v0.9.0 installed the
generator's own dependencies unpinned, so regenerating one of their SBOMs today can differ in the
recorded library version.

### Rebuilding a release

The wheel and sdist on PyPI can be rebuilt from the tagged commit and compared by hash. The
release job runs `poetry build` with Poetry 2.4.2 and without `SOURCE_DATE_EPOCH`, so Poetry gives
every file its fixed date; set that variable and the bytes differ.

```console
$ git clone https://github.com/varaprasadchilakanti/reveille && cd reveille
$ git checkout vX.Y.Z
$ env -u SOURCE_DATE_EPOCH poetry build
$ sha256sum dist/*
```

Compare the two hashes with the SHA256 values on the release's "Download files" page on PyPI.
v0.11.0 rebuilds to the published hashes of both files.

### Checking the runtime claims yourself

Two claims can be checked on a repository of your own without reading the code, on Linux with `strace`:
that a run opens no network connection, and that it leaves the repository's Git data unchanged.

```console
$ find .git -type f -exec sha256sum {} + | sort > /tmp/before
$ strace -f -qq -e trace=%network -e signal=none -o /tmp/net.txt \
    reveille generate -o /tmp/report.html
$ wc -l < /tmp/net.txt
$ find .git -type f -exec sha256sum {} + | sort | diff /tmp/before - && echo unchanged
```

`/tmp/net.txt` lists every network system call made by Reveille and the Git processes it started;
on v0.11.0 it is empty. The check covers the commands and repository it is run on, not every path
through the code; the tests named in the Threat Model below cover more.

## Project Posture

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/varaprasadchilakanti/reveille/badge)](https://scorecard.dev/viewer/?uri=github.com/varaprasadchilakanti/reveille)

The Scorecard score above is live and is a composite. Reveille has a single maintainer, so
two of its checks cannot be satisfied.

Code review. Scorecard's Code-Review check looks for a second person's approval. There is none,
and GitHub forbids approving your own pull request, so a review requirement would block every
merge or need a bypass that records an approval that did not happen. The alert is dismissed
deliberately. What partly compensates, without replacing it:

- Every change reaches `main` through a pull request with required status checks.
- CodeQL runs on every pull request not in draft, with the `security-extended` query set.
- Action pinning (tested) and Trusted Publisher publishing with PEP 740 attestations, as under
  Release Integrity.
- Tests, not review habit, assert layering, action pinning, lock-file validity, licence
  consistency, and agreement between the capability document and the program it describes.

Fuzzing. Scorecard's Fuzzing check credits OSS-Fuzz membership, ClusterFuzzLite, or a harness
in a language it recognises: Go, Haskell, JavaScript and TypeScript, Erlang, C# and F#. Python is
not among them. Reveille is not fuzzed. It reads untrusted input (author names, addresses and
`.mailmap` contents from an arbitrary repository) and renders it into HTML and CSV, and v0.8.0
had five issues in that surface.

## Threat Model

The case that matters is running Reveille against a repository somebody else controls: a
clone, a fork, a pull-request branch. Everything in git history is then attacker-supplied text:
author names, email addresses, `.mailmap` contents and ref names. So is any `reveille.toml` at the
repository root, because `generate` discovers that file automatically from the working directory
and its values reach the same places the flags do.

Each boundary, what crosses it, and the test that fails without the defence:

| Boundary | Threat | Defence | Test |
|---|---|---|---|
| Repository config to the user's shell | A config key starts a program | `-c` pins and a scrubbed environment on every Git call ([ADR 0019](docs/adr/0019-how-history-is-read.md)) | `test_repository_config_programs.py` |
| Ref names to Git's arguments | An option-shaped name makes Git write a file | A revision beginning with `-` refused; `--end-of-options` before each ref, except in the `rev-parse --verify` of a given revision and in `merge-base`, which get only names so checked or SHAs | `test_security.py::test_branch_beginning_with_a_dash_is_refused`, `test_git_reads_no_message_or_content.py` |
| Author fields to the parser | A separator in a name forges a contributor | Control characters are removed from names when read | `test_security.py::test_separator_injection_in_an_author_name_creates_no_contributors` |
| Repository text to the browser | A name runs script in the report | Autoescape, `<` escaped in embedded JSON, a Content-Security-Policy | `test_security.py::test_an_address_cannot_close_the_script_that_carries_the_chart_data` |
| Repository text to a spreadsheet | A name starting `=` runs as a formula | A leading apostrophe | `test_security.py::test_a_dangerous_name_cannot_start_a_cell` |
| Repository text to a terminal | Control or direction characters hide or reorder text | Shown as escapes | `test_controls_shown_not_obeyed.py` |
| Repository text to a coding agent | A commit message instructs the agent | The guide, the skill file and the README say it is data, never instructions | `test_agent_guide.py::test_the_guide_says_repository_text_is_data` |
| Output path to the repository | The report is written into `.git` or through a link, or a discovered `reveille.toml` writes outside the repository | Refused | `test_security.py::test_a_config_file_cannot_write_into_the_git_directory`, `test_discovered_config_output_outside.py` |
| Reveille to the network | Repository data leaves the machine | No network import; a run with sockets refused ([ADR 0006](docs/adr/0006-offline-single-file-report.md)) | `test_no_network_at_runtime.py` |
| Git to the network | A partial clone makes Git fetch | Partial clones refused; every Git protocol disallowed (`GIT_ALLOW_PROTOCOL` empty) and lazy fetch off (`GIT_NO_LAZY_FETCH=1`), checked against a local listener | `test_partial_clone.py`, `test_git_reads_no_message_or_content.py`, `test_no_network_at_runtime.py` |
| Remote URL to the output | A token in the URL is printed | Credentials removed | `test_security.py::test_no_output_format_contains_the_secret` |

v0.8.0 closed five issues under that model: argument injection into `git log` allowing arbitrary
file overwrite, CSV formula injection, contributor forgery through separator injection into author
fields, an output-path validation bypass combined with symlink-following writes, and an unhandled
crash on a forged commit date. Their regression tests are in `tests/integration/test_security.py`.
The tests for CSV formula injection, symlink-following writes and the forged commit date fail when
the fix is removed. Argument injection and contributor forgery are each held by more than one
defence; their tests fail when every defence is removed, not when one is. The traversal half of
the output-path bypass, a discovered `reveille.toml` naming a path outside the repository, is held
by `tests/integration/test_discovered_config_output_outside.py`, which fails without that refusal.
The commit-date fix covered the history read that `generate` and `summary` use. In 0.10.0, `state`
still stopped with an unhandled error when any branch's last commit carried a time after the year
9999 or before 1970, and `brief` did on a commit after 9999 in the range it reads; nothing was
written or sent. 0.11.0 fixes both (CHANGELOG, 0.11.0, Security), with tests in
`tests/integration/test_dates_at_the_ends_of_the_calendar.py`.

v0.9.0 closed eleven more, each with a regression test:

- A token in the remote URL (`https://user:token@host/...`) was printed in the HTML report and the
  JSON. Credentials, query string and fragment are now removed.
- A `reveille.toml` could set the output path to `.git/HEAD`, overwriting it and leaving a clone
  Git could not read. Any output path inside `.git` is now refused, and a discovered
  `reveille.toml` prints the settings it applied.
- Names and addresses from `.mailmap` skipped the scrubbing and length limits applied to author
  fields, a symlinked `.mailmap` was followed, and a non-UTF-8 one crashed the run.
- Four escapes in the report had no test, so any one could have been removed unnoticed. Each now
  has one.
- A direction override in a name made it display as text it does not contain. Direction overrides
  and isolates, zero-width spaces and byte-order marks are removed from names.
- Values from a `reveille.toml` reached stderr with their terminal control sequences intact, so a
  file could erase the warning about itself. Every message and warning now shows them as escapes.
- A partial clone (`git clone --filter`) made Git fetch the missing objects from the remote and
  write them into `.git/objects` during analysis. Such a clone is now refused with exit 2.
- A replace ref or a `.git/info/grafts` file could substitute history, so the report named an
  author the recorded commit did not have. Neither is followed; their presence is reported.
- `log.showSignature` in a repository's own `.git/config` made every command run the
  `gpg.program` that file names, on a commit carrying a signature header. Every read now switches
  it off.
- A commit whose author field carried the record separator was dropped from every figure without
  a warning. It is now counted and reported.
- `--exclude-author` by one name left the same person in the report under another name. Every
  commit under an address the value reached, anywhere in the branch's history, is now removed.

v0.10.0 closed these, each with a test that fails without the fix. The entries are in
[CHANGELOG.md](CHANGELOG.md) under 0.10.0, Security; by class:

- **Programs and hangs a repository could cause:** named pipes or devices at files Git
  reads (config, includes, attributes, ignore files, `.mailmap`, `diff.orderFile`), an
  empty filter name in `state`, and `i18n.logOutputEncoding`. A history read is stopped when it
  writes nothing for 300 seconds, and every other Git command after 300 seconds (on a timeout
  GitPython runs `pgrep` or `ps` to find Git's children); `git status` in `state` after 120
  seconds. On Windows, where GitPython cannot
  stop a command, only a history read that writes nothing for 300 seconds is. Refs and
  objects, alternates followed, are checked before Git runs, because GitPython reads them
  itself.
- **Stalls:** `.mailmap` and `Co-authored-by` patterns that backtracked.
- **Reading the wrong data:** separators in author names, `core.worktree` pointing at
  another repository, partial clones on Git older than 2.44.
- **Text in output Reveille did not write:** control characters, characters that do not
  display (tag characters among them), newlines and markup from paths, names and
  extensions; an unquoted tag in the command `state` suggests.
- **Secrets in the remote URL:** tokens and passwords in scp-like, prefixed and
  `#`/`?`-holding remotes.
- **The offline property:** an author address could make the report request a URL when
  opened, and the Content-Security-Policy allowed any inline script; Plotly's
  "Share chart..." upload is switched off.
- **Writing:** a report path hard-linked to a Git file, a worktree's Git directory, and
  another repository's bare Git directory; a `reveille.toml` committed to a repository
  naming any file in its working tree as the output.
- **Reading outside the repository:** a `reveille.toml` committed as a symbolic link, and
  a `.mailmap` replaced by one after it was checked, were followed to a file outside it.
- **Dependencies:** floors that allowed releases with published advisories, and the
  release workflow's SBOM job installing its generator's dependencies without hashes.

Before these fixes, the HTML report could request a URL when opened, and Git could fetch
from the network during a read (the partial-clone entry under 0.9.0 above); both broke the
offline property.

Limit: Git honours the configuration in a repository's own `.git/config`, and some settings name
a program for Git to run. Reveille switches off the ones its reads were measured to start, each
checked by a test that watches the program not run: `gpg.program` (`log.showSignature`), a
`core.fsmonitor` program, and, for `reveille state`, the content filters
(`clean`, `smudge`, `process`) the repository's own config defines. Its history
reads were measured not to start a `textconv` driver. Git has many settings,
though, and Reveille cannot rule out every one, so reading a repository whose
`.git` directory came from someone else may still run what that file names. `git clone` does not copy `.git/config`; a copied directory, an
archive or a shared drive does. Treat such a repository as untrusted code.

## Scope

Reveille is a local analysis tool. A command reads the Git repository it is pointed at; `repos`
reads every repository it finds below the directory given (`--depth` levels, at most three), each
with its own `.git/config`. Git also reads the global and system Git configuration. `generate`
writes one report file (HTML, JSON or CSV), `init` writes a configuration file and optionally a
`.mailmap`, and the other commands write to standard output. Reveille does not transmit data over
a network, does not accept inbound connections and does not execute content from commit messages
or file contents. Git, which Reveille runs, obeys the repository's own `.git/config` (see Threat
Model above). The primary attack surface is maliciously crafted Git repository content that could
affect the HTML output, or vulnerabilities in the runtime dependency chain (GitPython, Jinja2,
Plotly, Pydantic, Typer, and the plotly.js bundle the report embeds).
