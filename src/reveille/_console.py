# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""The installed `reveille` command: the CLI, imported where Ctrl-C ends it cleanly.

Importing the CLI and building its commands takes a moment. A Ctrl-C then printed a
Python traceback; once a command runs, Typer exits 130 without one. A Ctrl-C in the
first few hundredths of a second, while Python starts and the package loads, still
can.
"""

from __future__ import annotations

import os
import signal
import sys
from typing import Any


def _end_by_interrupt() -> None:
    """End the process by SIGINT, so a shell sees 130 as for any interrupted command."""
    if os.name != "nt":
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGINT)
    raise SystemExit(130)


def _unraisable(hook: Any) -> Any:
    """Wrap `sys.unraisablehook`: a Ctrl-C Python could not raise ends the process.

    One that lands in an import lock's callback is otherwise printed and dropped,
    and the command runs on.
    """

    def handle(unraisable: Any) -> None:
        if isinstance(unraisable.exc_value, KeyboardInterrupt):
            _end_by_interrupt()
        hook(unraisable)

    return handle


def main() -> None:
    """Run the CLI; a Ctrl-C while it loads or builds its commands ends the process by that signal.

    Once a command runs, Typer turns a Ctrl-C into exit 130 itself, through the
    command's clean-up, so the hook is Python's own again by then.
    """
    hook = sys.unraisablehook
    sys.unraisablehook = _unraisable(hook)
    try:
        try:
            from reveille.cli import app
        finally:
            sys.unraisablehook = hook
        app()
    except KeyboardInterrupt:
        _end_by_interrupt()
