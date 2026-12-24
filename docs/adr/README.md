# Architecture Decision Records

Each record captures one decision that shaped Reveille, the situation
that forced it, and what it cost. They exist so a decision is not
silently reversed by someone who never saw the reasoning — and so a
decision that *should* be reversed can be, with its original argument in
view rather than reconstructed from memory.

A record is written when a decision is hard to infer from the code.
Routine choices do not need one.

Records are immutable once accepted. A decision that changes gets a new
record that supersedes the old one; the old record stays unedited, and
this index marks it superseded. The history is the point.

## Format

**Context** — the situation and the constraint. **Decision** — what was
chosen, stated plainly. **Consequences** — what this costs, including
what it rules out. **Status** — Proposed, Accepted, Superseded by NNNN (wholly or
in part), or Deprecated. From 0032 on, a closing `**Confirmation:**` line names the test that
should fail if the decision is undone.

For earlier records the index's "Confirmed by" column names a test that cites or exercises the
record, so no accepted record is edited; "—" means the record is wholly superseded. That the named
test would fail if the decision were undone is a judgement: `test_adr_index.py` checks only that
it exists.

## Index

| # | Decision | Status | Confirmed by |
|---|---|---|---|
| [0001](0001-exclude-merge-commits.md) | Merge commits are excluded unconditionally | Accepted | `test_merge_commits.py` |
| [0002](0002-email-as-identity-key.md) | Email is the contributor identity key | Accepted; extended by 0020; partly superseded by 0023 | `test_exclude_a_person.py` |
| [0003](0003-bisect-left-for-percentile-ties.md) | Percentiles use lower-bound ranking | Accepted | `test_ranking.py::test_tied_composite_scores_receive_lower_bound_percentile` |
| [0004](0004-single-pass-numstat-read.md) | History is read in a single `git log --numstat` pass | Superseded by 0019 | — |
| [0005](0005-commit-concentration-not-bus-factor.md) | The concentration metric is not called a bus factor | Accepted | `test_summary.py::test_concentration_carries_the_bus_factor_caveat` |
| [0006](0006-offline-single-file-report.md) | The report is a single offline file | Accepted; bundle source superseded by 0027 | `test_cli.py::test_no_markup_attribute_fetches_a_remote_resource` |
| [0007](0007-apache-2-0-licence.md) | The licence moves from MIT to Apache-2.0 | Accepted; §5 qualified by 0009 | `test_licence.py` |
| [0008](0008-output-provenance-and-schema-version.md) | Output records its own provenance and declares a schema version | Accepted; partly superseded by 0021 | `test_provenance.py::test_schema_version_is_the_first_key` |
| [0009](0009-contributor-licence-agreement.md) | A contributor licence agreement is required for pull requests | Accepted | `test_cla_gate.py` |
| [0010](0010-ranking-is-opt-in.md) | The contributor ranking is opt-in, and distribution is measured instead | Accepted; Lorenz population changed by 0017 | `test_ranking_presentation.py` |
| [0011](0011-filters-choose-the-listing-not-the-analysis.md) | A filter chooses who is listed, not what the figures are about | Accepted; partly superseded by 0017 | `test_filter_disclosure.py` |
| [0012](0012-the-repository-profile-is-a-table.md) | The repository profile is three measures in a table, not five on a radar | Accepted; partly superseded by 0016 | `test_profile.py` |
| [0013](0013-who-changes-what-is-opt-in-and-area-first.md) | "Who changes what" is opt-in, and organised by area, not by person | Accepted | `test_area_authors.py` |
| [0014](0014-co-authors-are-a-separate-fact.md) | Co-authors are read from trailers and reported as a separate fact | Accepted | `test_co_authors.py` |
| [0015](0015-an-interface-for-agents.md) | An interface for agents: summary, who-changed, stdout and bounded lists | Accepted; `--limit` extended to HTML by 0029 | `test_agent_interface.py` |
| [0016](0016-the-profile-shape-returns-as-a-flower.md) | The repository profile's shape returns, as six separate petals beside the table (above it on a narrow screen) | Accepted | `test_file_charts.py::test_six_separate_petals_in_inline_svg` |
| [0017](0017-distribution-figures-count-people.md) | The distribution figures count people; automated accounts are stated beside them | Accepted | `test_people_and_automation.py` |
| [0018](0018-replace-refs-are-not-honoured.md) | Reveille reads the objects its hashes name; replace refs are not honoured | Accepted | `test_replace_refs.py` |
| [0019](0019-how-history-is-read.md) | How history is read: an allowlisted log, and nothing lost without a word | Accepted; partly superseded by 0033 | `test_unreadable_commits.py` |
| [0020](0020-exclude-author-removes-a-person-by-address.md) | `--exclude-author` removes a person by every address the value reaches | Accepted | `test_exclude_a_person.py` |
| [0021](0021-what-provenance-records-about-filters-and-time.md) | What provenance records about filters and time | Accepted; values of path and commit exclusions, superseded by 0035 if accepted | `test_provenance.py::test_records_filters_as_stated_parameters` |
| [0022](0022-a-brief-from-a-point.md) | A brief from a point: `reveille brief --from` | Accepted; partly superseded by 0025 | `test_brief.py` |
| [0023](0023-noreply-addresses-fold-on-the-account-number.md) | GitHub noreply addresses fold on the account number | Accepted | `test_git_reader.py::test_both_forms_take_the_accounts_address` |
| [0024](0024-the-state-of-a-repository-now.md) | The state of a repository now: `reveille state` | Accepted | `test_state.py` |
| [0025](0025-brief-starts-at-the-latest-tag.md) | `brief` starts at the latest tag when no point is given | Accepted; which tag with `--until`, superseded by 0031 | `test_brief_tag_before_until.py` |
| [0026](0026-many-repositories-one-row-each.md) | Many repositories, one row each: `reveille repos` | Accepted; exit-code consequence superseded by 0028, what counts as a working tree by 0030 | `test_repos.py` |
| [0027](0027-the-report-embeds-a-pinned-cartesian-bundle.md) | The report embeds a pinned plotly.js cartesian bundle, with its licences | Accepted | `test_vendored_bundle.py` |
| [0028](0028-repos-exits-2-when-nothing-was-read.md) | `repos` exits 2 when no repository it found could be read | Accepted | `test_repos.py` |
| [0029](0029-the-html-names-a-bounded-list.md) | The HTML report names at most 1,000 people, or `--limit` | Accepted | `test_html_names_a_bounded_list.py` |
| [0030](0030-repos-reads-a-git-link-and-no-store-twice.md) | `repos` reads a `.git` link, and gives a used Git directory no row of its own | Accepted | `test_repos.py::test_a_git_directory_a_working_tree_here_uses_is_not_a_row_of_its_own` |
| [0031](0031-brief-until-starts-at-a-tag-before-it.md) | `brief --until` starts at the latest tag on or before that day | Accepted | `test_brief_tag_before_until.py` |
| [0032](0032-gitpython-stays-the-runner.md) | GitPython stays as the Git runner | Accepted | `test_layering.py::test_the_probe_can_actually_see_a_framework` |
| [0033](0033-line-counts-are-read-in-chunks.md) | Line counts are read in chunks, by up to eight Git processes | Accepted | `test_chunked_history_read.py::test_chunks_give_the_bytes_one_git_log_gives` |
| [0034](0034-changed-with-lists-co-changed-files.md) | `changed-with` lists the files that changed in the same commits as a path | Accepted | `test_changed_with.py::test_files_are_ranked_by_the_commits_they_shared` |
| [0035](0035-path-and-commit-exclusions-are-recorded.md) | Path and commit exclusions are recorded as given; author exclusions stay a count | Accepted | `test_provenance.py::test_records_filters_as_stated_parameters` |
| [0036](0036-how-reveille-runs-git.md) | How Reveille runs Git: no transport, no writes, pinned settings, refusals | Accepted; partly superseded by 0039 | `test_repository_config_programs.py::test_no_read_runs_the_signature_program` |
| [0037](0037-what-reveille-may-overwrite.md) | What Reveille may overwrite: a named path, an earlier report, never a link or Git's files | Accepted | `test_default_output_cannot_replace_files.py` |
| [0038](0038-only-the-repository-mailmap-is-read.md) | Only the repository's own `.mailmap` is read; `mailmap.file` and `mailmap.blob` are named, not applied | Accepted | `test_other_mailmaps_named.py::test_each_key_set_is_named` |
| [0039](0039-the-command-unsets-git-config.md) | The command unsets `GIT_CONFIG`, so `git config` reads what Git's reads use | Proposed | `test_git_config_variable_refused.py::test_with_it_set_the_repositorys_own_configuration_is_still_checked` |

## Drift since acceptance

An accepted record is not edited. Where one has drifted from the program without its
decision changing, the drift is noted here instead; where its decision changed, a later record
supersedes it, and the table says so.

- **0001.** The `no_merges=True` wording is old; the decision holds and is tested. Not stated in
  the record: a change made only in a merge commit, such as a conflict resolution, is not counted,
  and a person whose only commits are merges does not appear.
- **0002.** A bare repository has no working-tree `.mailmap`; from 0.9.0 Reveille reads the one
  committed at `HEAD`, as Git does.
- **0003.** The decision holds. The defect its context describes did not occur: `.index` on a
  sorted list already returned the first equal element.
- **0005.** The report labels the figure "Hold Half the Commits". The helper it names,
  `_compute_commit_concentration` in the renderer, is now `commit_concentration` in
  `domain/concentration.py`.
- **0006.** The bundled Plotly (7.1.0) is about 4.8 MB, not 3.5, and holds 55 `https://` strings,
  not 16, some of them map-tile endpoints. What keeps them unused is the trace-type allowlist
  for the figures built in Python (bar, pie, scatter), which the tests enforce; the page script
  also draws a heatmap (see 0012). Offline at run time is recorded in 0019. This describes the
  full bundle of the installed plotly; from 0.10.0 the report embeds the pinned plotly.js 4.1.1
  cartesian bundle instead (0027): 1.5 MB, with 11 `https://` strings, none of them a map-tile
  endpoint (measured 2026-10-23). The bundle is still read once per process, now by
  `_vendored()`; `get_plotlyjs()` and `_PLOTLY_JS_BUNDLE` are gone.
- **0007.** The Poetry version named is the one at the time. From 0.10.0 Reveille vendors the
  plotly.js bundle (0027), with its licences in `THIRD-PARTY-NOTICES.txt`; Reveille's own
  `NOTICE` is still not created.
- **0009.** "Its third bullet" means 0007's second, §5. The Linux Foundation page reads "they
  desire for the project to have the ability..."; the friction it names is under its own
  heading, "What complications can arise from using a CLA?", not in the same paragraph. Not
  stated in the record: the checkbox is not asked of a pull request opened by an app (account
  type `Bot`, such as Dependabot), whose commits still need a sign-off; and a signed-off commit
  stating "I, <name> <address>, hereby add my Signed-off-by to this commit: <full SHA>" signs off
  an earlier commit that has none. Both are in `.github/workflows/cla.yml`.
- **0010.** Its DORA sentence is not supported by the DORA guide and was removed from the
  published documents in 0.9.0. A `rank` field, in table order, remains in JSON and CSV with
  ranking off; a known issue. Commit concentration was not removed: the report shows it as
  "Hold Half the Commits" beside the Gini. Like 0005's figure, it counts the fewest contributors
  holding at least half the commits, not a majority.
- **0012.** The figures built in Python are bar, pie and scatter; the page script also draws a
  heatmap, which the tests check is registered in the bundle.
- **0018, 0024.** "Every Git command" means every read of the repository. The calls that find
  it and read no objects and no index (`git version`, `rev-parse --show-toplevel` and
  `--absolute-git-dir`, `config --file --no-includes`) run before the pins are set.
- **0019.** Every run also counts the merges left out (`rev-list --count --merges`) and reads
  author addresses for noreply folding (0023): five history reads, none of them per commit.
- **0020.** An author exclusion costs two more `git log` reads, not one: with
  `--exclude-author` set, `summary` on this repository ran five where it runs three without.
- **0022.** `--from` is resolved in two steps, `git rev-parse --verify --quiet <revision>` and then
  the result with `^{commit}`, without `--end-of-options`: peeling first would search for
  `^{commit}` after `:/`. A value starting with `-` is refused before either runs. "Text under
  1 KB" is a typical size, not a bound: the lists are bounded by count, and long names make it
  longer.
- **0022, 0024.** Schema 1.2 was never released; the brief and state documents first ship
  together as `schema_version` 1.3, in 0.10.0.
- **0024.** "Text under 2 KB" is a typical size, not a bound: each list shows at most ten items,
  and ten untracked files with 200-byte names made `state` print 2,373 bytes.
- **0028.** "No repository found" is exit 1 only when every directory in the search was listed.
  Finding none while a directory could not be listed is exit 2, and the message says how many
  were not searched, since they may hold one.
- **0032.** GitPython does a third job: `repo.config_reader` parses the repository's configuration
  to find a promisor remote or `extensions.partialClone`, and no Git program runs for it.
- Undated measurements in 0004, 0005 and 0006 were measured when each record was written.
