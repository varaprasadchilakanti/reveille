# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""The Git time limits SECURITY.md and the user guide state are the ones in the code.

The mechanism is tested at a patched few seconds; this binds the values.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from reveille.adapters.git_reader import GIT_TIMEOUT_SECONDS, STATUS_TIMEOUT_SECONDS

pytestmark = pytest.mark.unit

_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("document", ["SECURITY.md", "docs/USER_GUIDE.md"])
def test_the_documents_state_the_code_s_limits(document: str) -> None:
    text = " ".join((_ROOT / document).read_text(encoding="utf-8").split())
    # Every time limit the documents give for stopping Git, in the sentences that say so.
    sentences = [s for s in re.split(r"(?<=\.) ", text) if "stopped" in s or "stop " in s]
    stated = [int(n) for s in sentences for n in re.findall(r"(?<![\d,])(\d+) seconds", s)]

    assert GIT_TIMEOUT_SECONDS in stated and STATUS_TIMEOUT_SECONDS in stated, stated
    assert set(stated) <= {GIT_TIMEOUT_SECONDS, STATUS_TIMEOUT_SECONDS}, stated
