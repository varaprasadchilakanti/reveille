"""Unit tests for reveille.adapters.git_reader module-level helpers.

The GitReader class itself requires a real repository and is covered by
the integration suite. These tests exercise the numstat parser directly,
with no filesystem or subprocess access.
"""

from __future__ import annotations

import datetime
import re

import pytest
from git import GitCommandError

from reveille.adapters import git_reader
from reveille.adapters.git_reader import (
    GitReader,
    _areas_from_chunks,
    _bounded_match_key,
    _co_author_identities,
    _co_author_value,
    _directory_prefixes,
    _exclusion_requests,
    _exclusion_unreadable,
    _identity,
    _iter_numstat,
    _Mailmap,
    _match_key,
    _normalise_github_noreply,
    _numstat_by_commit,
    _parse_log_record,
    _parse_mailmap_line,
    _record_area_changes,
    _resolve_identity,
    _split_records,
    _sum_numstat,
    _well_formed_shas,
)
from reveille.exceptions import RepositoryError


def _expanded(values: list[str], mailmap: _Mailmap) -> set[str]:
    """Every form the exclusion values reach, together."""
    return set().union(*_exclusion_requests(values, mailmap).values())


@pytest.mark.unit
class TestSumNumstat:
    """Tests for _sum_numstat, the `git log --numstat` block parser."""

    def test_empty_block_totals_zero(self) -> None:
        assert _sum_numstat("") == (0, 0)

    def test_whitespace_only_block_totals_zero(self) -> None:
        assert _sum_numstat("\n\n") == (0, 0)

    def test_single_line_returns_its_counts(self) -> None:
        assert _sum_numstat("3\t1\tmodule_a.py") == (3, 1)

    def test_multiple_lines_are_summed(self) -> None:
        block = "3\t1\tmodule_a.py\n10\t4\tmodule_b.py\n0\t7\tmodule_c.py"
        assert _sum_numstat(block) == (13, 12)

    def test_leading_blank_line_is_ignored(self) -> None:
        # git emits a blank line between the format header and the
        # numstat block, so the parser always receives one.
        assert _sum_numstat("\n5\t2\tmodule_a.py") == (5, 2)

    def test_binary_file_contributes_zero(self) -> None:
        # Binary files report a literal '-' for both counts.
        assert _sum_numstat("-\t-\tlogo.png") == (0, 0)

    def test_binary_and_text_files_mix_correctly(self) -> None:
        block = "-\t-\tlogo.png\n4\t2\tmodule_a.py"
        assert _sum_numstat(block) == (4, 2)

    def test_rename_path_form_is_parsed(self) -> None:
        # A rename renders the path as `old => new` in a single field.
        assert _sum_numstat("2\t1\tsrc/{old.py => new.py}") == (2, 1)

    def test_malformed_line_is_skipped(self) -> None:
        block = "not-a-numstat-line\n6\t3\tmodule_a.py"
        assert _sum_numstat(block) == (6, 3)

    def test_negative_counts_are_not_credited(self) -> None:
        # git never emits these; isdigit() rejects them rather than
        # letting a malformed value subtract from the total.
        assert _sum_numstat("-4\t-2\tmodule_a.py") == (0, 0)

    def test_the_total_is_what_the_file_list_counts(self) -> None:
        """The total reads the lines the file list reads, without decoding paths."""
        block = "\n".join(
            [
                "",
                "3\t1\tplain.py",
                "-\t-\tlogo.png",
                '7\t0\t"quoted\\tname.txt"',
                "2\t5\tsrc/{old.py => new.py}",
                "4\t4",
                "x\ty\tz",
                "9\t1\ta\tb",
            ]
        )
        files = list(_iter_numstat(block))

        assert _sum_numstat(block) == (sum(f[1] for f in files), sum(f[2] for f in files))
        assert _sum_numstat(block) == (21, 7)


@pytest.mark.unit
class TestNormaliseGithubNoreply:
    """Folding GitHub noreply addresses on the account number (ADR 0023)."""

    TABLE = _Mailmap(
        noreply_accounts={
            "111": "111+alice2@users.noreply.github.com",
            "222": "222+alice@users.noreply.github.com",
            "333": "333+carol@users.noreply.github.com",
        },
        noreply_usernames={"carol": "333+carol@users.noreply.github.com"},
    )

    def test_a_renamed_account_folds_to_its_current_username(self) -> None:
        for address in (
            "111+alice@users.noreply.github.com",
            "111+alice2@users.noreply.github.com",
        ):
            assert _normalise_github_noreply(address, self.TABLE) == (
                "111+alice2@users.noreply.github.com"
            )

    def test_two_accounts_that_used_one_username_stay_apart(self) -> None:
        assert _normalise_github_noreply("222+alice@users.noreply.github.com", self.TABLE) != (
            _normalise_github_noreply("111+alice@users.noreply.github.com", self.TABLE)
        )

    def test_a_legacy_address_joins_only_an_unambiguous_account(self) -> None:
        assert _normalise_github_noreply("carol@users.noreply.github.com", self.TABLE) == (
            "333+carol@users.noreply.github.com"
        )
        address = "alice@users.noreply.github.com"
        assert _normalise_github_noreply(address, self.TABLE) == address, "two accounts used it"

    def test_folding_is_idempotent(self) -> None:
        once = _normalise_github_noreply("111+alice@users.noreply.github.com", self.TABLE)
        assert _normalise_github_noreply(once, self.TABLE) == once

    @pytest.mark.parametrize(
        "address",
        [
            "alice@example.com",
            "12345+alice@users.noreply.gitlab.com",
            "team+alice@users.noreply.github.com",
            "999+nobody@users.noreply.github.com",
            "",
        ],
    )
    def test_anything_else_is_unchanged(self, address: str) -> None:
        assert _normalise_github_noreply(address, self.TABLE) == address

    def test_the_domain_matches_case_insensitively(self) -> None:
        assert _normalise_github_noreply("333+Carol@Users.NoReply.GitHub.Com", self.TABLE) == (
            "333+carol@users.noreply.github.com"
        )


@pytest.mark.unit
class TestResolveIdentity:
    """Tests for _resolve_identity, mailmap and noreply resolution combined."""

    def test_unmapped_ordinary_address_passes_through(self) -> None:
        assert _resolve_identity("Alice", "alice@example.com", _Mailmap()) == (
            "Alice",
            "alice@example.com",
        )

    def test_without_an_account_table_the_address_is_kept_whole(self) -> None:
        assert _resolve_identity("Alice", "99+alice@users.noreply.github.com", _Mailmap()) == (
            "Alice",
            "99+alice@users.noreply.github.com",
        )

    def test_mailmap_entry_on_raw_address_wins(self) -> None:
        mailmap = _Mailmap(
            by_email={"99+alice@users.noreply.github.com": ("Alice Real", "alice@example.com")}
        )
        assert _resolve_identity("Alice", "99+alice@users.noreply.github.com", mailmap) == (
            "Alice Real",
            "alice@example.com",
        )

    def test_mailmap_entry_on_normalised_address_also_matches(self) -> None:
        # An entry written against the legacy form catches the prefixed form.
        mailmap = _Mailmap(
            by_email={"alice@users.noreply.github.com": ("Alice Real", "alice@example.com")}
        )
        assert _resolve_identity("Alice", "99+alice@users.noreply.github.com", mailmap) == (
            "Alice Real",
            "alice@example.com",
        )

    def test_raw_mailmap_entry_takes_precedence_over_normalised(self) -> None:
        mailmap = _Mailmap(
            by_email={
                "99+alice@users.noreply.github.com": ("Raw Match", "raw@example.com"),
                "alice@users.noreply.github.com": ("Normalised Match", "norm@example.com"),
            }
        )
        assert _resolve_identity("Alice", "99+alice@users.noreply.github.com", mailmap) == (
            "Raw Match",
            "raw@example.com",
        )

    def test_mailmap_lookup_is_case_insensitive_on_the_raw_address(self) -> None:
        mailmap = _Mailmap(by_email={"alice@example.com": ("Alice Real", "alice@example.com")})
        assert _resolve_identity("Alice", "ALICE@example.com", mailmap) == (
            "Alice Real",
            "alice@example.com",
        )

    def test_mailmap_target_that_is_a_noreply_address_is_left_alone(self) -> None:
        # The mailmap states intent explicitly; it is not second-guessed.
        mailmap = _Mailmap(
            by_email={"alice@example.com": ("Alice", "7+alice@users.noreply.github.com")}
        )
        assert _resolve_identity("Alice", "alice@example.com", mailmap) == (
            "Alice",
            "7+alice@users.noreply.github.com",
        )


@pytest.mark.unit
class TestResolveIdentityFourFieldForm:
    """Tests for the four-field form, which matches on name and email together."""

    def test_four_field_entry_matches_when_name_and_email_agree(self) -> None:
        mailmap = _Mailmap(
            by_name_and_email={
                ("daniel brown", "daniel@oldcorp.test"): ("Dan Brown", "dan@newcorp.test")
            }
        )
        assert _resolve_identity("Daniel Brown", "daniel@oldcorp.test", mailmap) == (
            "Dan Brown",
            "dan@newcorp.test",
        )

    def test_four_field_entry_ignored_when_the_name_differs(self) -> None:
        """The whole point of the form: a shared address, distinguished by name."""
        mailmap = _Mailmap(
            by_name_and_email={
                ("daniel brown", "shared@corp.test"): ("Dan Brown", "dan@newcorp.test")
            }
        )
        assert _resolve_identity("Erica Stone", "shared@corp.test", mailmap) == (
            "Erica Stone",
            "shared@corp.test",
        )

    def test_four_field_matching_is_case_insensitive_on_both_fields(self) -> None:
        mailmap = _Mailmap(
            by_name_and_email={
                ("commit name", "commit@email.xx"): ("Proper Name", "proper@email.xx")
            }
        )
        assert _resolve_identity("CoMmIt NaMe", "CoMmIt@EmAiL.xX", mailmap) == (
            "Proper Name",
            "proper@email.xx",
        )

    def test_four_field_entry_wins_over_an_email_only_entry(self) -> None:
        """Git prefers the most specific match; name plus email is more specific."""
        mailmap = _Mailmap(
            by_email={"shared@corp.test": ("Generic", "generic@corp.test")},
            by_name_and_email={
                ("daniel brown", "shared@corp.test"): ("Dan Brown", "dan@newcorp.test")
            },
        )
        assert _resolve_identity("Daniel Brown", "shared@corp.test", mailmap) == (
            "Dan Brown",
            "dan@newcorp.test",
        )
        # A different contributor on the same address still falls back.
        assert _resolve_identity("Erica Stone", "shared@corp.test", mailmap) == (
            "Generic",
            "generic@corp.test",
        )


@pytest.mark.unit
class TestResolveIdentityEmailOnlyForm:
    """Tests for the email-only form, which replaces the address but keeps the name."""

    def test_commit_name_is_preserved(self) -> None:
        mailmap = _Mailmap(by_email={"commit@example.com": (None, "proper@example.com")})
        assert _resolve_identity("Alice", "commit@example.com", mailmap) == (
            "Alice",
            "proper@example.com",
        )

    def test_each_commit_keeps_its_own_name(self) -> None:
        mailmap = _Mailmap(by_email={"shared@example.com": (None, "proper@example.com")})
        assert _resolve_identity("Alice", "shared@example.com", mailmap)[0] == "Alice"
        assert _resolve_identity("Bob", "shared@example.com", mailmap)[0] == "Bob"


@pytest.mark.unit
def test_c1_controls_are_removed_from_names() -> None:
    """U+009B is CSI: some terminals obey it, given as UTF-8, like ESC [."""
    from reveille.adapters.git_reader import _strip_control_chars

    assert _strip_control_chars("Ana\x9b31m Silva\x85") == "Ana31m Silva"


@pytest.mark.unit
class TestCoAuthorValue:
    """Tests for _co_author_value, which reads one `Co-authored-by` value."""

    def test_a_name_and_address_are_split(self) -> None:
        assert _co_author_value("Ana Lima <ana@e.test>") == ("Ana Lima", "ana@e.test")

    @pytest.mark.parametrize("value", ["Ana <>", "Ana <a>b>", "Ana a@e.test>"])
    def test_an_empty_or_unbracketed_address_is_malformed(self, value: str) -> None:
        assert _co_author_value(value) is None


@pytest.mark.unit
def test_a_mailmap_name_keeps_a_vertical_tab_and_form_feed_as_git_does() -> None:
    # `git check-mailmap` (Git 2.56) trims space, tab, CR and LF only.
    assert _parse_mailmap_line("\vP\f <p@e.test> \tC\r <c@e.test>") == (
        "\vP\f",
        "p@e.test",
        "C",
        "c@e.test",
    )


@pytest.mark.unit
def test_an_address_standing_in_for_a_name_is_cleaned_as_a_name() -> None:
    """An empty name shows the address; a bidi override in it must not reach the name."""
    sha = "a" * 40
    record = "\x1f".join([sha, "\u200b", "\u202eev@e.test", "0", sha])

    commit = _parse_log_record(record, _Mailmap(), set(), {sha: sha}, set())

    assert commit is not None
    assert (commit.author_name, commit.author_email) == ("ev@e.test", "\u202eev@e.test")


@pytest.mark.unit
def test_a_co_author_address_standing_in_for_a_name_is_cleaned_as_a_name() -> None:
    found, _ = _co_author_identities("<\u202eev@e.test>", _Mailmap(), set(), set(), "a@e.test")

    assert found == (("ev@e.test", "\u202eev@e.test"),)


@pytest.mark.unit
def test_an_undatable_record_is_dropped_when_nobody_counts_it() -> None:
    """The count is optional; without it the record is still skipped, not raised."""
    sha = "a" * 40
    record = "\x1f".join([sha, "A", "a@e.test", "99999999999999999999", sha])

    assert _parse_log_record(record, _Mailmap(), set(), {sha: sha}, set()) is None


@pytest.mark.unit
def test_a_four_field_entry_naming_someone_else_adds_nothing() -> None:
    mailmap = _Mailmap(
        by_name_and_email={("daniel brown", "daniel@old.test"): ("Dan Brown", "dan@new.test")}
    )

    assert _expanded(["Erica Stone"], mailmap) == {"erica stone"}


@pytest.mark.unit
class TestMatchKey:
    """Tests for _match_key, the form an exclusion is compared in."""

    def test_format_characters_spacing_form_and_case_are_ignored(self) -> None:
        assert _match_key(" ANA\u2060  Silva\u00ad ") == _match_key("Ana Silva")
        assert _match_key("Jose\u0301") == _match_key("Jos\u00e9")

    def test_the_comparison_is_bounded(self) -> None:
        """A crafted multi-megabyte name costs a bounded comparison, cut alike on both sides."""
        assert len(_match_key("a" * 5_000_000)) == 4096
        assert _match_key("a" * 4096 + "b") == _match_key("a" * 4096 + "c")

    def test_a_name_on_many_commits_is_normalised_once(self) -> None:
        _bounded_match_key.cache_clear()

        for _ in range(1000):
            _match_key("Ana Silva")

        assert _bounded_match_key.cache_info().misses == 1


@pytest.mark.unit
def test_with_nothing_excluded_no_identity_is_compared(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every commit is read through `_identity`: a comparison nobody asked for costs each."""

    def refuse(value: str) -> str:
        raise AssertionError(f"compared {value!r} with nothing excluded")

    monkeypatch.setattr(git_reader, "_match_key", refuse)

    assert _identity("Ana", "ana@e.test", _Mailmap(), set()) == ("Ana", "ana@e.test", set())


@pytest.mark.unit
def test_a_mailmap_entry_without_a_name_adds_only_its_address() -> None:
    mailmap = _Mailmap(
        by_email={"old@e.test": (None, "new@e.test")},
        by_name_and_email={("ana", "ana@old.test"): (None, "ana@new.test")},
    )

    assert _expanded(["OLD@e.test", "Ana"], mailmap) == {
        "old@e.test",
        "new@e.test",
        "ana",
        "ana@new.test",
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    "path", ["a/b/c.py", "a", "ab/c", "a b/c d/e", "a//b", "/a", "a/", "d\ufffd/x"]
)
def test_an_area_a_path_is_in_is_one_of_its_prefixes(path: str) -> None:
    """The lookup gives what comparing the path with every area gave."""
    areas = {"a", "a/b", "ab", "a b", "a b/c d", "a/b/c.py", "", "d\ufffd", "a/b/c"}

    compared = {a for a in areas if path.startswith(a + "/") or path == a}

    assert _directory_prefixes(path) & areas == compared


@pytest.mark.unit
def test_a_long_name_is_cut_with_a_mark() -> None:
    """A cut name says it was cut, so it is not read as the whole name."""
    name, _, _ = _identity("n" * 1000, "a@e.test", _Mailmap(), set())

    assert name == "n" * 256 + "\u2026"


_SHA = "a" * 40


def _header(*fields: str) -> bytes:
    return "\x1f".join(fields).encode()


@pytest.mark.unit
@pytest.mark.parametrize(
    "forged",
    [
        _header(_SHA, "F", "f@e.test", "0", "b" * 40),
        _header(_SHA, "F", "f@e.test", "0", _SHA, "x"),
    ],
    ids=["other-end", "six-fields"],
)
def test_a_forged_record_beside_the_real_one_leaves_the_real_one_read(forged: bytes) -> None:
    """Only a five-field record with the same commit hash at both ends counts as one."""
    real = _header(_SHA, "A", "a@e.test", "0", _SHA)

    assert _well_formed_shas([real, forged], {_SHA: _SHA}) == {_SHA: _SHA}


@pytest.mark.unit
def test_a_record_whose_ends_differ_is_not_read() -> None:
    record = _header(_SHA, "F", "f@e.test", "0", "b" * 40).decode()

    assert _parse_log_record(record, _Mailmap(), set(), {_SHA: _SHA}, set()) is None


_TO_NEW = _Mailmap(by_email={"a@e.test": ("New", "n@e.test")})


@pytest.mark.unit
def test_a_name_from_before_the_mailmap_still_excludes() -> None:
    """A value copied from `git log` names the commit's own author, not the mapped one."""
    assert _identity("Old", "a@e.test", _TO_NEW, {"old"})[2] == {"old"}


@pytest.mark.unit
def test_a_co_author_name_from_before_the_mailmap_still_excludes() -> None:
    matched: set[str] = set()

    found, _ = _co_author_identities("Old <a@e.test>", _TO_NEW, {"old"}, matched, "x@e.test")

    assert (found, matched) == ((), {"old"})


@pytest.mark.unit
def test_the_raw_fields_are_scrubbed_before_the_mailmap_and_the_exclusions() -> None:
    """A control character inside a recorded field neither escapes the map nor an exclusion."""
    assert _identity("Ol\x07d", "a\x07@e.test", _TO_NEW, {"old"}) == ("New", "n@e.test", {"old"})


@pytest.mark.unit
def test_what_the_mailmap_gives_is_scrubbed_as_the_commit_s_own_fields_are() -> None:
    hostile = _Mailmap(by_email={"a@e.test": ("\u202eNe\x07w", "n\x07@e.test")})

    assert _identity("A", "a@e.test", hostile, set())[:2] == ("New", "n@e.test")
    found, _ = _co_author_identities("A <a@e.test>", hostile, set(), set(), "x@e.test")
    assert found == (("New", "n@e.test"),)


@pytest.mark.unit
def test_a_mailmap_entry_for_the_account_maps_its_legacy_address() -> None:
    """A legacy address joined to its account takes the entry written for the account."""
    mailmap = _Mailmap(
        by_email={"1+ana@users.noreply.github.com": ("Ana Real", "ana@real.test")},
        noreply_usernames={"ana": "1+ana@users.noreply.github.com"},
    )

    assert _resolve_identity("ana", "ana@users.noreply.github.com", mailmap) == (
        "Ana Real",
        "ana@real.test",
    )


@pytest.mark.unit
def test_numstat_read_whole_takes_a_rename_s_destination() -> None:
    a, b = "a" * 40, "b" * 40
    tokens = [
        a.encode(),
        b"\n1\t0\tx => src/m.py",
        b"0\t0\t",
        b"d/old.py",
        b"d/new.py",
        b.encode(),
        b"\n2\t1\tf",
    ]

    assert _numstat_by_commit(tokens, [a, b]) == {
        a: [("x => src/m.py", 1, 0), ("d/new.py", 0, 0)],
        b: [("f", 2, 1)],
    }


@pytest.mark.unit
def test_numstat_read_whole_refuses_a_commit_out_of_order() -> None:
    """A path named like a hash, where a file is due, cannot start a commit."""
    a, b = "a" * 40, "b" * 40

    with pytest.raises(RepositoryError, match="where another commit was due"):
        _numstat_by_commit([a.encode(), b"\n1\t0\tf", b"c" * 40], [a, b])


@pytest.mark.unit
def test_numstat_read_whole_refuses_output_ending_inside_a_rename() -> None:
    a = "a" * 40

    with pytest.raises(RepositoryError, match="ended inside a rename"):
        _numstat_by_commit([a.encode(), b"\n0\t0\t", b"d/old.py"], [a])


@pytest.mark.unit
def test_numstat_read_whole_refuses_output_that_leaves_out_the_last_commit() -> None:
    a, b = "a" * 40, "b" * 40

    with pytest.raises(RepositoryError, match="left out a commit"):
        _numstat_by_commit([a.encode(), b"\n1\t0\tf"], [a, b])


@pytest.mark.unit
def test_numstat_read_whole_decodes_a_path_as_the_main_read_does() -> None:
    a = "a" * 40

    assert _numstat_by_commit([a.encode(), b"\n1\t0\tcaf\xe9.txt"], [a]) == {
        a: [("caf\ufffd.txt", 1, 0)]
    }


@pytest.mark.unit
def test_numstat_read_whole_counts_a_binary_file_as_zero_lines() -> None:
    a = "a" * 40

    assert _numstat_by_commit([a.encode(), b"\n-\t-\timage.png"], [a]) == {a: [("image.png", 0, 0)]}


_HEADER = re.compile(rb"\x01m[0-9a-f]{40} ([0-9]*)")
_ONE = b"\x01m" + b"a" * 40 + b" 1700000000"


@pytest.mark.parametrize("split", [False, True], ids=["one-run", "header-ends-a-run"])
def test_only_the_line_feed_git_writes_is_taken_off_a_first_name(split: bool) -> None:
    """A directory named with a leading line feed is its own area, first name or not."""
    tokens = [_ONE, b"\n\nlead/a.py", b"\nother/b.py"]
    remaining = {"lead", "\nlead", "other", "\nother"}
    found: dict[str, datetime.date | None] = dict.fromkeys(remaining)

    if split:
        when, after = _record_area_changes(tokens[:1], _HEADER, None, remaining, found)
        _record_area_changes(tokens[1:], _HEADER, when, remaining, found, after)
    else:
        _record_area_changes(tokens, _HEADER, None, remaining, found)

    assert remaining == {"lead", "other"}


def test_a_chunk_ending_on_a_header_keeps_the_next_name_whole() -> None:
    """Git's output is read in chunks; one can end right after a commit's header."""
    chunks = [_ONE + b"\0", b"\n\nlead/a.py\0"]
    remaining = {"lead", "\nlead"}
    found: dict[str, datetime.date | None] = dict.fromkeys(remaining)

    _areas_from_chunks(chunks, _HEADER, remaining, found, lambda: None)

    assert remaining == {"lead"}


def test_a_separator_split_across_two_reads_still_ends_a_record() -> None:
    """changed-with's separator is 33 bytes; a read can end anywhere inside it."""
    separator = b"\x01" + b"f" * 32
    output = b"one" + separator + b"two" + separator + b"three"
    for cut in range(1, len(output)):
        for second in range(cut + 1, len(output) + 1):
            chunks = [output[:cut], output[cut:second], output[second:]]
            got = _split_records([c for c in chunks if c], separator, lambda: None)
            assert got == [b"one", b"two", b"three"], (cut, second)


def _failure() -> GitCommandError:
    """A failure whose command line and output hold an address, as Git's can."""
    return GitCommandError(
        ["git", "log", "--format=%an <%ae>"],
        128,
        stderr=b"fatal: bad object 0123abc",
        stdout=b"p5@e.test",
    )


def test_an_unreadable_exclusion_history_gives_only_git_s_error() -> None:
    message = str(_exclusion_unreadable("main", _failure()))

    assert "fatal: bad object 0123abc" in message
    assert "@e.test" not in message
    assert "%ae" not in message


def test_an_excluded_path_check_gives_only_git_s_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Failing:
        def log(self, *args: object) -> str:
            raise _failure()

    reader = GitReader.__new__(GitReader)
    monkeypatch.setattr(reader, "_git", _Failing, raising=False)

    with pytest.raises(RepositoryError) as caught:
        reader._paths_never_changed("main", ["a.py"])

    assert "fatal: bad object 0123abc" in str(caught.value)
    assert "@e.test" not in str(caught.value)
