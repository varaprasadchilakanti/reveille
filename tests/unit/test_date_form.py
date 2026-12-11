# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""A date is taken only as YYYY-MM-DD, as the help, the guide and the error say.

`date.fromisoformat` also reads `20200101` and ISO week dates (`2020-W01-1` is
2019-12-30), which a reader of the help would not expect.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reveille.cli import ExitCode, app
from reveille.config import parse_day, read_config_file
from reveille.exceptions import ConfigurationError

_NOT_A_DAY = ["20200101", "2020-W01-1", "2020W011", "2020-001", "2020-1-1", "2020-01-01\n"]
_NOT_A_DAY += ["٢٠٢٠-01-01", "2020-02-30", ""]


def test_a_day_is_read() -> None:
    assert parse_day("2020-02-29") == datetime.date(2020, 2, 29)


@pytest.mark.parametrize("text", _NOT_A_DAY)
def test_any_other_form_is_refused(text: str) -> None:
    with pytest.raises(ValueError):
        parse_day(text)


@pytest.mark.parametrize("text", [t for t in _NOT_A_DAY if t])
@pytest.mark.parametrize("flag", ["--since", "--until"])
def test_the_command_line_refuses_any_other_form(flag: str, text: str, tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["summary", "--repo", str(tmp_path), flag, text])

    assert result.exit_code == ExitCode.CANNOT_RUN
    assert "must be a date in YYYY-MM-DD form" in result.stderr


@pytest.mark.parametrize("text", _NOT_A_DAY)
@pytest.mark.parametrize("field", ["since", "until"])
def test_the_configuration_file_refuses_any_other_form(
    field: str, text: str, tmp_path: Path
) -> None:
    config = tmp_path / "reveille.toml"
    config.write_text(f"[report]\n{field} = {json.dumps(text)}\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="Expected YYYY-MM-DD"):
        read_config_file(config)
