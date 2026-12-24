# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

r"""A suggested command runs as shown, and a refused value reads as text output writes it.

Text output writes a byte that is not UTF-8 as `\xNN`. Quoted by `shlex`, a
path holding one gave a command the shell took literally; `repr` gave
`'\udcff'` where every other line says `\xff`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from reveille.undecoded import SHOWN_ESCAPED, quoted, shell_word

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("plain", "plain"),
        ("a b", "'a b'"),
        ("wt\udcff", "$'wt\\xff'"),
        ("it's\udcff", "$'it\\'s\\xff'"),
        ("back\\\udcff", "$'back\\\\\\xff'"),
        ("nl\n\udcff", "$'nl\\x0a\\xff'"),
    ],
)
def test_shell_word(text: str, word: str) -> None:
    assert shell_word(text) == word


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("name", [b"wt\xff", b"it's \xfe\\x"])
def test_bash_reads_the_word_back_as_the_same_bytes(tmp_path: Path, name: bytes) -> None:
    try:
        target = Path(os.fsdecode(bytes(tmp_path) + b"/" + name))
        target.mkdir()
    except (OSError, UnicodeError):  # Windows decodes file names strictly
        pytest.skip("this file system refuses the name")

    script = f"printf %s {shell_word(str(target))}"
    out = subprocess.run(
        [shutil.which("bash") or "bash", "-c", script], check=True, capture_output=True
    ).stdout

    assert out == bytes(target)


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("a\udcffb", "'a\\xffb'"),
        ("\udc80\udcff", "'\\x80\\xff'"),
        ("\\udcff", "'\\\\udcff'"),
        ("\\\udcff", "'\\\\\\xff'"),
        ("it's", '"it\'s"'),
    ],
)
def test_quoted_writes_an_undecoded_byte_as_text_output_does(text: str, shown: str) -> None:
    assert quoted(text) == shown


def test_the_characters_quoted_are_those_text_output_escapes() -> None:
    """A suggested command quotes exactly what text output shows as an escape."""
    from reveille.adapters.renderer import _UNSHOWABLE
    from reveille.cli import _TERMINAL_UNSAFE

    # Each table on its own: a code point missing from one is not hidden by the other.
    # The renderer writes CR and LF as `\r` and `\n` before its table; the CLI writes
    # LF as `\x0a` in `_one_line` and keeps it in a message.
    assert set(_UNSHOWABLE) == SHOWN_ESCAPED - {0x0A, 0x0D}
    assert set(_TERMINAL_UNSAFE) == SHOWN_ESCAPED - {0x0A}


def test_the_chart_label_escapes_are_text_output_escapes() -> None:
    """A chart label escapes direction controls and invisibles, a part of the one set."""
    from reveille.adapters.renderer import _DIRECTION_CONTROLS, _INVISIBLE

    assert set(_DIRECTION_CONTROLS) | set(_INVISIBLE) <= SHOWN_ESCAPED


@pytest.mark.parametrize(
    ("text", "word"),
    [
        (f"v1{chr(0x2028)}x", "$'v1\\xe2\\x80\\xa8x'"),
        (f"v{chr(0xE0041)}", "$'v\\xf3\\xa0\\x81\\x81'"),
        (f"v{chr(0x85)}", "$'v\\xc2\\x85'"),
        ("a\nb", "$'a\\x0ab'"),
        # Text output shows these as they are, so the word does too.
        (f"a{chr(0x200D)}b", f"'a{chr(0x200D)}b'"),
        (f"a{chr(0xA0)}b", f"'a{chr(0xA0)}b'"),
        (f"a{chr(0x2028)}{chr(0xA0)}", f"$'a\\xe2\\x80\\xa8{chr(0xA0)}'"),
        ("a\tb", "$'a\\x09b'"),
    ],
)
def test_a_character_text_output_escapes_is_quoted_as_an_escape(text: str, word: str) -> None:
    assert shell_word(text) == word


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize(
    "text", ["it's", f"v1{chr(0x2028)}x", f"v{chr(0xE0041)}", "a\nb", f"c{chr(0x85)}\udcff"]
)
@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
def test_bash_reads_an_escaped_character_back(text: str, locale: str) -> None:
    out = subprocess.run(
        [shutil.which("bash") or "bash", "-c", f"printf '%s\\0' {shell_word(text)}"],
        check=True,
        capture_output=True,
        env={**os.environ, "LC_ALL": locale},
    ).stdout
    assert out.decode("utf-8", "surrogateescape") == text + "\0"
