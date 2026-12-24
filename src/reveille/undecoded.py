# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

r"""Write the bytes Git gave that are not UTF-8 as `\xNN`, in JSON as in text.

Git's output is read with `surrogateescape`, so each such byte is a lone
surrogate. JSON can carry one only as a `\udcNN` escape, which a strict parser
refuses. Standard library only.
"""

from __future__ import annotations

import json
import re
import shlex
from typing import Any

# The bytes `surrogateescape` maps (U+DC80 to U+DCFF), then any other lone surrogate.
_UNDECODED = re.compile("[\ud800-\udfff]")


def _escape(match: re.Match[str]) -> str:
    code = ord(match.group())
    return f"\\x{code - 0xDC00:02x}" if 0xDC80 <= code <= 0xDCFF else f"\\u{code:04x}"


def as_escapes(value: Any) -> Any:
    r"""Return `value` with each lone surrogate in its strings written as an escape.

    Args:
        value: A string, or a JSON document of dicts, lists and scalars.

    Returns:
        The same shape, with `\xNN` for an undecoded byte, as text output writes it.
    """
    if isinstance(value, str):
        return _UNDECODED.sub(_escape, value)
    if isinstance(value, dict):
        return {as_escapes(key): as_escapes(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [as_escapes(item) for item in value]
    return value


def json_text(document: Any, **options: Any) -> str:
    """Serialise `document` as JSON with no lone surrogate in it.

    Args:
        document: The document.
        **options: As for `json.dumps`.

    Returns:
        The JSON text.
    """
    text = json.dumps(document, **options)
    # With `ensure_ascii`, a lone surrogate can only appear as this escape.
    return json.dumps(as_escapes(document), **options) if "\\ud" in text else text


#: The code points text output shows as an escape, the one list the CLI's and the
#: renderer's tables are built from. A tab is one: shown raw, `b<tab>c` reads as spaces,
#: as Git's own quoting of paths says. Each output writes a line feed its own way, and
#: the renderer a carriage return too. A table rather than a regex range, which CodeQL
#: flags (py/overly-large-range).
SHOWN_ESCAPED = frozenset(
    code
    for block in (
        range(0x00, 0x20),  # C0 controls: tab, line feed, CR and ESC among them
        range(0x7F, 0xA0),  # DEL and the C1 controls
        (0x061C, 0x200E, 0x200F),  # ALM, LRM, RLM: implicit direction marks
        (0x2028, 0x2029),  # line and paragraph separators: a line break to many readers
        range(0x202A, 0x202F),  # LRE, RLE, PDF, LRO, RLO: embeddings and overrides
        range(0x2066, 0x206A),  # LRI, RLI, FSI, PDI: direction isolates
        (0x200B, 0xFEFF),  # zero-width space and byte order mark: show as nothing
        range(0x2060, 0x2065),  # word joiner and invisible operators
        range(0xE0000, 0xE0080),  # tag characters: ASCII a model reads and a person cannot see
    )
    for code in block
)


def shell_word(text: str) -> str:
    r"""Quote `text` as one shell word, so a suggested command runs as shown.

    A byte that is not UTF-8 is written `\xNN` on output, and a character in
    `SHOWN_ESCAPED` (a control, a direction mark, U+2028, a tag character) as an
    escape in text output; a shell would take either literally, so such a word
    is quoted `$'...'`, where `\xNN` is that byte, or the character's UTF-8
    bytes, again. bash reads that form; dash 0.5.12 does not.

    Args:
        text: A path or name, as decoded from Git or the file system.

    Returns:
        The word, quoted as `shlex.quote` does when it holds no such byte or
        character.
    """
    if not _UNDECODED.search(text) and not any(ord(c) in SHOWN_ESCAPED for c in text):
        return shlex.quote(text)
    escaped = []
    for character in text:
        code = ord(character)
        if 0xDC80 <= code <= 0xDCFF:
            escaped.append(f"\\x{code - 0xDC00:02x}")
        elif character in "\\'":
            escaped.append("\\" + character)
        elif code < 0x20 or code == 0x7F:
            escaped.append(f"\\x{code:02x}")
        elif code in SHOWN_ESCAPED:
            # Its UTF-8 bytes: bash reads `\u` as the character only in a UTF-8 locale.
            escaped.extend(f"\\x{byte:02x}" for byte in character.encode())
        else:
            escaped.append(character)
    return "$'" + "".join(escaped) + "'"


def quoted(text: str) -> str:
    r"""Return `repr(text)`, with an undecoded byte as `\xNN`, as text output writes it.

    Args:
        text: A value as given, read with `surrogateescape`.

    Returns:
        The quoted value; `'x\xff'`, where `repr` gives `'x\udcff'`.
    """
    # Only an escape `repr` wrote: one preceded by an even run of backslashes.
    return re.sub(r"(?<!\\)((?:\\\\)*)\\udc([89a-f][0-9a-f])", r"\1\\x\2", repr(text))
