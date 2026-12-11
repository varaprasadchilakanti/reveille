# SPDX-FileCopyrightText: 2026 Vara Prasad Chilakanti
# SPDX-License-Identifier: Apache-2.0

"""The licence table in COMPLIANCE.md is what each runtime dependency's own metadata says.

Each package's licence is read as an SPDX expression from `License-Expression`, else from
`License`, else from its licence file: two packages state only "BSD License", and the
"Neither the name" clause tells BSD-3-Clause from BSD-2-Clause. A package not installed here
(colorama, Windows only) is checked for its row alone.
"""

from __future__ import annotations

import importlib.metadata
import re
import tomllib
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]

_SPDX_OF_LICENSE_FIELD = {
    "MIT": "MIT",
    "BSD-3-Clause": "BSD-3-Clause",
    "ISC License": "ISC",
    "ISC": "ISC",
}
#: Licences that set a condition on the licence of a work that includes them.
_COPYLEFT = re.compile(r"\b(A|L)?GPL|\bMPL|\bEUPL|\bCDDL|\bEPL|\bOSL|\bCC-BY-SA", re.IGNORECASE)


def _table() -> dict[str, str]:
    """Return the COMPLIANCE.md table as package name to licence."""
    text = (ROOT / "docs" / "COMPLIANCE.md").read_text(encoding="utf-8")
    section = text.split("**What Reveille runs on.**", 1)[1]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2 or cells[0] in ("Licence", "---"):
            continue
        for package in cells[1].split(","):
            name = re.sub(r"\s*\(.*\)$", "", package.strip())
            rows[name.lower()] = cells[0]
    return rows


def _runtime_packages() -> list[str]:
    lock = tomllib.loads((ROOT / "poetry.lock").read_text(encoding="utf-8"))
    return sorted(
        str(package["name"]).lower()
        for package in lock["package"]
        if "main" in package.get("groups", ["main"])
    )


def _licence_text(distribution: importlib.metadata.Distribution) -> str:
    for file in distribution.files or []:
        if re.search(r"dist-info/(licenses/)?LICEN[CS]E", str(file), re.IGNORECASE):
            return file.read_text(encoding="utf-8")
    return ""


def _spdx(name: str) -> str | None:
    """Return a package's licence as SPDX, read from what it installed; None if not installed."""
    try:
        distribution = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    metadata = distribution.metadata
    expression = metadata.get("License-Expression")
    if expression:
        return str(expression)
    declared = _SPDX_OF_LICENSE_FIELD.get((metadata.get("License") or "").strip())
    if declared:
        return declared
    text = _licence_text(distribution)
    if "Permission is hereby granted, free of charge" in text:
        return "MIT"
    if "Redistribution and use in source and binary forms" in text:
        return "BSD-3-Clause" if "Neither the name" in text else "BSD-2-Clause"
    return f"unknown: {metadata.get('License')!r}"


def test_every_runtime_dependency_has_one_row() -> None:
    assert sorted(_table()) == _runtime_packages()


@pytest.mark.parametrize("package", _runtime_packages())
def test_each_row_says_what_the_package_says(package: str) -> None:
    found = _spdx(package)
    if found is None:
        pytest.skip(f"{package} is not installed on this platform")

    assert _table()[package] == found


@pytest.mark.parametrize("package", _runtime_packages())
def test_no_runtime_dependency_is_copyleft(package: str) -> None:
    """The row is checked on every platform; the installed metadata where the package is."""
    found = _spdx(package) or ""

    assert not _COPYLEFT.search(_table()[package]), package
    assert not _COPYLEFT.search(found), f"{package}: {found}"


def _click_licence() -> str:
    """Return the licence of the Click that Typer runs on.

    Typer 0.27 bundles Click as `typer._click`, with Click's licence beside it; an earlier
    Typer, as at the dependency floors, requires Click as a package of its own.
    """
    bundled = Path(importlib.metadata.distribution("typer").locate_file("typer/_click/LICENSE.txt"))
    if bundled.is_file():
        return bundled.read_text(encoding="utf-8")
    return _licence_text(importlib.metadata.distribution("click"))


def test_the_click_typer_runs_on_carries_its_bsd_3_licence() -> None:
    text = _click_licence()

    assert "Redistribution and use in source and binary forms" in text
    assert "Neither the name" in text
