# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A Ctrl-C before a command runs ends the process by SIGINT, without a traceback.

Each case runs in a child interpreter: ending by a signal would end the test run.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys

import pytest

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(os.name == "nt", reason="ends by a POSIX signal"),
]

_INTERRUPTED_IMPORT = """
import sys

class Interrupting:
    def find_spec(self, name, path=None, target=None):
        if name == "reveille.cli":
            raise KeyboardInterrupt
        return None

sys.meta_path.insert(0, Interrupting())
from reveille._console import main
main()
"""

_INTERRUPT_PYTHON_COULD_NOT_RAISE = """
import sys, types
from reveille._console import _unraisable

called = []
hook = _unraisable(lambda u: called.append(u))
hook(types.SimpleNamespace(exc_value=ValueError("other")))
assert called, "anything else goes to the hook it wraps"
hook(types.SimpleNamespace(exc_value=KeyboardInterrupt()))
print("ran on")
"""


def _run(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False
    )


def test_a_ctrl_c_while_the_cli_loads_ends_by_the_signal() -> None:
    result = _run(_INTERRUPTED_IMPORT)

    assert result.returncode == -signal.SIGINT, result.stderr
    assert "Traceback" not in result.stderr


def test_a_ctrl_c_python_could_not_raise_still_ends_the_process() -> None:
    result = _run(_INTERRUPT_PYTHON_COULD_NOT_RAISE)

    assert result.returncode == -signal.SIGINT, result.stderr
    assert "ran on" not in result.stdout


def test_main_runs_the_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    import reveille.cli
    from reveille import _console

    ran: list[bool] = []
    monkeypatch.setattr(sys, "unraisablehook", sys.unraisablehook)  # main() wraps it
    monkeypatch.setattr(reveille.cli, "app", lambda: ran.append(True))

    _console.main()

    assert ran == [True]


def test_an_interrupt_in_main_ends_by_the_signal(monkeypatch: pytest.MonkeyPatch) -> None:
    import reveille.cli
    from reveille import _console

    def interrupted() -> None:
        raise KeyboardInterrupt

    sent: list[tuple[int, int]] = []
    monkeypatch.setattr(sys, "unraisablehook", sys.unraisablehook)  # main() wraps it
    monkeypatch.setattr(reveille.cli, "app", interrupted)
    monkeypatch.setattr(_console.signal, "signal", lambda *args: None)
    monkeypatch.setattr(_console.os, "kill", lambda pid, sig: sent.append((pid, sig)))

    with pytest.raises(SystemExit) as stopped:
        _console.main()

    assert sent == [(os.getpid(), signal.SIGINT)]
    assert stopped.value.code == 130


def test_the_hook_passes_on_what_is_not_an_interrupt_and_ends_on_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import types

    from reveille import _console

    passed: list[object] = []
    ended: list[bool] = []
    monkeypatch.setattr(_console, "_end_by_interrupt", lambda: ended.append(True))
    hook = _console._unraisable(passed.append)

    other = types.SimpleNamespace(exc_value=ValueError("x"))
    hook(other)
    assert passed == [other] and not ended

    hook(types.SimpleNamespace(exc_value=KeyboardInterrupt()))
    assert ended == [True]


_HOOK_DURING_AND_AFTER = """
import sys

seen = []

class Watching:
    def find_spec(self, name, path=None, target=None):
        if name == "reveille.cli":
            seen.append(sys.unraisablehook is not sys.__unraisablehook__)
        return None

sys.meta_path.insert(0, Watching())
sys.argv = ["reveille", "--version"]
from reveille._console import main
try:
    main()
except SystemExit:
    pass
print(seen, sys.unraisablehook is sys.__unraisablehook__)
"""


def test_the_hook_is_ours_while_loading_and_python_s_once_a_command_runs() -> None:
    """A command's own clean-up must run on a Ctrl-C, so the hook is not left in place."""
    result = _run(_HOOK_DURING_AND_AFTER)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "[True] True"


def test_both_installed_commands_start_at_the_guarded_entry() -> None:
    import tomllib
    from pathlib import Path

    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    scripts = tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["poetry"]["scripts"]

    assert scripts == {"reveille": "reveille._console:main", "reile": "reveille._console:main"}
