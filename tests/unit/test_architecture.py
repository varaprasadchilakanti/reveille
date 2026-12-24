"""Architectural fitness functions.

An architectural fitness function is a test whose subject is a *structural
property* of the system rather than a behaviour: the build fails when the shape
stops holding, not when a feature breaks. The term is from Ford, Parsons and
Kua, *Building Evolutionary Architectures* (2017), and `docs/ARCHITECTURE.md`
records it as the lineage for the checks in this repository.

The tests here complement rather than duplicate the ones already in place.
`test_layering.py` asserts the dependency rule by importing each module in a
subprocess and inspecting `sys.modules`, which catches a framework arriving
through any path including a transitive one. These assert properties that a
runtime probe cannot see: the *direction* of first-party imports, what a module
is permitted to do, and whether two surfaces that must stay in step have.

Each is written against the source with `ast` rather than with a text search.
That matters more than it sounds: a structural check built on `grep` matches
comments, docstrings and strings, so it can pass while the property it names is
false — which is exactly the failure mode these exist to prevent, and one this
project has shipped before.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

import pytest

import reveille
from reveille.config import ReportConfig

_SRC = Path(reveille.__file__).parent
_CONFIG_SOURCE = _SRC / "config.py"


def _modules() -> list[Path]:
    """Every Python module in the package, `__init__.py` included.

    `__init__.py` is included because it executes at import: an `import socket`
    there would otherwise be invisible to the offline check, the dependency
    direction check and the filesystem-write check.
    """
    return sorted(_SRC.rglob("*.py"))


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _package_of(path: Path) -> str:
    """The dotted package a module lives in, e.g. `reveille.adapters`."""
    return ".".join(["reveille", *path.relative_to(_SRC).parts[:-1]])


def _resolve_relative(path: Path, node: ast.ImportFrom) -> str:
    """Resolve `from ..services import x` to `reveille.services`.

    `node.level` is the number of leading dots: one means the current package,
    two means its parent, and so on.
    """
    parts = _package_of(path).split(".")
    drop = node.level - 1
    base = parts[: len(parts) - drop] if drop else parts
    return ".".join([*base, *(node.module.split(".") if node.module else [])])


def _imported_names(path: Path) -> set[str]:
    """Every module name this file imports directly, dotted form preserved.

    Relative imports are resolved to their absolute form. Skipping them --
    which this did, via `node.level == 0` -- left every dependency-direction
    guard blind to `from ..services import report`, which is ordinary Python
    and the most natural way to write an intra-package import. All four
    forbidden directions were reachable that way with the guards still green.
    """
    names: set[str] = set()
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module if node.level == 0 else _resolve_relative(path, node)
            if not module:
                continue
            names.add(module)
            names.update(f"{module}.{a.name}" for a in node.names)
    return names


def _rel(path: Path) -> str:
    return path.relative_to(_SRC).as_posix()


def _loop_values(loop: ast.For, name: str) -> set[str]:
    """String constants this `for` loop binds to `name`.

    Handles both `for field in ("since", "until")` and the tuple-unpacking
    form `for key, field in (("title", "title"), ("output", "output_path"))`,
    resolving which column `name` unpacks from.

    Scoped to one loop on purpose. Resolving by name across the whole module
    let a loop that merely *mentioned* a field satisfy the guard without
    assigning it -- the documentary-constant defect in a different costume.
    The caller only asks about loops whose body actually assigns `kwargs[name]`.
    """
    if not isinstance(loop.iter, ast.Tuple | ast.List | ast.Set):
        return set()

    if isinstance(loop.target, ast.Name) and loop.target.id == name:
        return {
            element.value
            for element in loop.iter.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        }

    if not isinstance(loop.target, ast.Tuple):
        return set()

    values: set[str] = set()
    for index, element in enumerate(loop.target.elts):
        if not (isinstance(element, ast.Name) and element.id == name):
            continue
        for row in loop.iter.elts:
            if not isinstance(row, ast.Tuple | ast.List) or index >= len(row.elts):
                continue
            cell = row.elts[index]
            if isinstance(cell, ast.Constant) and isinstance(cell.value, str):
                values.add(cell.value)
    return values


def _subscript_assignment_keys(node: ast.AST) -> tuple[set[str], set[str]]:
    """Keys assigned via `x[...] = ...` under `node`: (literals, variable names)."""
    literals: set[str] = set()
    variables: set[str] = set()
    for inner in ast.walk(node):
        targets: list[ast.expr] = []
        if isinstance(inner, ast.Assign):
            targets = list(inner.targets)
        elif isinstance(inner, ast.AnnAssign | ast.AugAssign):
            targets = [inner.target]
        for target in targets:
            if not isinstance(target, ast.Subscript):
                continue
            if isinstance(target.slice, ast.Constant) and isinstance(target.slice.value, str):
                literals.add(target.slice.value)
            elif isinstance(target.slice, ast.Name):
                variables.add(target.slice.id)
    return literals, variables


# Modules that can open a socket. `urllib.parse` is deliberately absent: it
# parses strings and reaches nothing.
_NETWORK_MODULES = frozenset(
    {
        "socket",
        "ssl",
        "ftplib",
        "smtplib",
        "poplib",
        "imaplib",
        "telnetlib",
        "webbrowser",
        "requests",
        "httpx",
        "aiohttp",
        "urllib.request",
        "urllib.error",
        "http.client",
        "xmlrpc.client",
    }
)


@pytest.mark.unit
class TestOfflineGuarantee:
    """Reveille makes no network call. That is product behaviour, not a detail."""

    def test_no_module_imports_a_network_capability(self) -> None:
        """The property is asserted at the source, not only at runtime.

        An end-to-end test can only show that a *particular* run made no
        request. This shows that no module names a network-capable import.

        Stated precisely, because the earlier wording -- "no code path could,
        because nothing capable of opening a socket is imported at all" -- was
        stronger than any static check can support. The package imports
        GitPython, which dispatches dynamically through `repo.git.<anything>`,
        and `git fetch` reaches the network. That path is closed by
        `TestFilesystemWrites._READ_ONLY_GIT`, which allowlists the three
        subcommands actually used, not by this test. The behavioural claim
        holds; it is held up by two guards rather than one.
        """
        offenders: list[str] = []
        for module in _modules():
            for name in _imported_names(module):
                root = name.split(".")[0]
                if name in _NETWORK_MODULES or (root in _NETWORK_MODULES and root != "urllib"):
                    offenders.append(f"{_rel(module)} imports {name}")

        assert not offenders, "network-capable imports in the package: " + "; ".join(offenders)

    def test_no_module_imports_dynamically_or_shells_out(self) -> None:
        """A static import check is only as good as the imports being static.

        `importlib.import_module("socket")` and `subprocess.run(["curl", ...])`
        both defeat the check above completely, and both passed it. Neither is
        used anywhere in the package, so forbidding them outright costs nothing
        and closes the two obvious ways round the property.
        """
        escapes = frozenset({"importlib", "subprocess", "runpy", "ctypes", "multiprocessing"})
        offenders = [
            f"{_rel(module)} imports {name}"
            for module in _modules()
            for name in _imported_names(module)
            if name.split(".")[0] in escapes
        ]
        builtins_used = [
            f"{_rel(module)}:{node.lineno} __import__()"
            for module in _modules()
            for node in ast.walk(_tree(module))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "__import__"
        ]

        assert not offenders + builtins_used, (
            "dynamic import or subprocess escape hatch: " + "; ".join(offenders + builtins_used)
        )


@pytest.mark.unit
class TestDependencyDirection:
    """`CLI → Service → Domain ← Adapters`. Arrows point one way."""

    def test_domain_does_not_import_outward(self) -> None:
        """The domain is the centre; nothing outside it may be pulled in.

        `domain/ranking.py` imports `RankingWeights` from `config.py`, which is
        the one documented exception and is not an outward layer -- see
        docs/ARCHITECTURE.md. Everything else is forbidden.
        """
        forbidden = ("reveille.adapters", "reveille.services", "reveille.cli")
        offenders = [
            f"{_rel(m)} imports {name}"
            for m in _modules()
            if m.parent.name == "domain"
            for name in _imported_names(m)
            if name.startswith(forbidden)
        ]

        assert not offenders, "domain reaches outward: " + "; ".join(offenders)

    def test_services_do_not_import_the_cli(self) -> None:
        """The service holds no opinion about output devices.

        It reports progress by emitting events to a callback; whether those
        become a spinner, log lines or nothing is the CLI's decision.
        """
        offenders = [
            f"{_rel(m)} imports {name}"
            for m in _modules()
            if m.parent.name == "services"
            for name in _imported_names(m)
            if name.startswith("reveille.cli")
        ]

        assert not offenders, "service layer reaches the CLI: " + "; ".join(offenders)

    def test_adapters_do_not_import_each_other(self) -> None:
        """Two adapters coupled together are one adapter with two names.

        The git reader and the renderer sit on opposite sides of the domain and
        must be replaceable independently.
        """
        offenders: list[str] = []
        for module in _modules():
            if module.parent.name != "adapters":
                continue
            for name in _imported_names(module):
                if name.startswith("reveille.adapters") and module.stem not in name:
                    offenders.append(f"{_rel(module)} imports {name}")

        assert not offenders, "adapters are coupled: " + "; ".join(offenders)

    @pytest.mark.parametrize(
        ("framework", "owner"),
        [
            ("git", "adapters/git_reader.py"),
            ("plotly", "adapters/renderer.py"),
            ("jinja2", "adapters/renderer.py"),
            ("typer", "cli.py"),
            ("click", "cli.py"),
        ],
    )
    def test_each_framework_is_imported_by_its_owner_alone(
        self, framework: str, owner: str
    ) -> None:
        """An import inside a function is an import too.

        `test_layering.py` sees only what loads when a module is imported, so
        `capabilities.py` imported Typer inside a function with every guard green.
        """
        importers = [
            _rel(m)
            for m in _modules()
            if any(
                name == framework or name.startswith(f"{framework}.") for name in _imported_names(m)
            )
        ]

        assert set(importers) <= {owner}, importers


@pytest.mark.unit
class TestFilesystemWrites:
    """Reveille never modifies the repository it reads."""

    # The only modules that may write: the renderer produces the report,
    # `init` scaffolds a config file the user explicitly asked for, and
    # `replacing` is the one routine both write files through.
    _MAY_WRITE = frozenset({"adapters/renderer.py", "init.py", "replacing.py"})

    # Attribute calls that create, modify or delete something on disk. The
    # original set was five `pathlib` methods, which missed `os.remove`,
    # `shutil.rmtree`, `os.makedirs` and `Path.rename` entirely.
    _WRITE_CALLS = frozenset(
        {
            "write_text",
            "write_bytes",
            "mkdir",
            "makedirs",
            "touch",
            "unlink",
            "removedirs",
            "rmdir",
            "rmtree",
            "rename",
            "renames",
            "copy2",
            "copyfile",
            "copytree",
            "symlink",
            "symlink_to",
            "hardlink_to",
            "chmod",
            "lchmod",
            "chown",
        }
    )

    # Names that also belong to ordinary types -- `str.replace`, `list.remove`,
    # `dict.copy`. Matching these on any receiver produced a false positive on
    # `capabilities.py`'s `str.replace`, so they count only when called on a
    # filesystem module. A guard that cries wolf gets weakened by whoever hits
    # it next, which is how a guard stops guarding.
    _AMBIGUOUS_WRITE_CALLS = frozenset(
        {"remove", "replace", "copy", "move", "link", "truncate", "writelines"}
    )
    _FS_MODULES = frozenset({"os", "shutil", "path"})

    # Git subcommands reached through `repo.git.<name>()`. An allowlist rather
    # than a blocklist, because this is the one call class that can genuinely
    # modify the repository being read -- `self._repo.git.gc()` mutates it, and
    # `git fetch` would also break the offline claim. GitPython dispatches
    # dynamically, so any attribute name is a valid command and a blocklist
    # would only ever cover the ones somebody thought of. Anything not listed
    # here fails the guard until a human adds it with a reason.
    #
    # `update_environment` is not a Git command: it sets environment variables
    # for every later one, and runs nothing. It is here to set
    # GIT_NO_LAZY_FETCH, which stops Git fetching from a partial clone's remote.
    #
    # `cat_file` reads one object -- the `.mailmap` committed at HEAD, which a
    # bare repository's identity resolution needs -- and writes nothing.
    # `for_each_ref` lists the replace refs that are present and not followed
    # (ADR 0018), and writes nothing.
    #
    # `describe`, `merge_base` and `ls_tree` read refs, ancestry and a tree.
    # `status` would rewrite the index, but every call runs with
    # GIT_OPTIONAL_LOCKS=0, which stops it (ADR 0024).
    # `show_ref` has no form that writes (refs are written by update-ref);
    # `--verify` checks that one exact ref exists. Measured with Git 2.55: the
    # Git directory and tree were byte-identical after it, and no configured
    # program started.
    _READ_ONLY_GIT = frozenset(
        {
            "log",
            "rev_list",
            "rev_parse",
            "version",
            "update_environment",
            "cat_file",
            "for_each_ref",
            "describe",
            "merge_base",
            "ls_tree",
            "status",
            "show_ref",
            "check_ignore",
        }
    )

    # Subcommands that read in one form and write in another: `git config k v`
    # writes, `git worktree add` writes, `git symbolic-ref HEAD refs/x` writes.
    # Each is allowed only with literal arguments in its read form.
    _READ_FORMS: ClassVar[dict[str, Callable[[list[str]], bool]]] = {
        "config": lambda args: bool({"--get", "--get-regexp", "--get-all", "--list"} & set(args)),
        "worktree": lambda args: args[:1] == ["list"],
        "symbolic_ref": lambda args: len([a for a in args if not a.startswith("-")]) == 1,
    }

    # Members of a GitPython `Repo` the package may touch at all. Measured
    # from the source, not guessed: `git_reader.py` uses exactly these.
    #
    # `_READ_ONLY_GIT` above only matches the shape `repo.git.<cmd>()`. Of
    # seven ways to write through GitPython, it saw two:
    # `repo.config_writer()`, `repo.index.commit()`, `repo.create_tag()`,
    # an aliased `g = repo.git; g.gc()` and `getattr(repo.git, "gc")()` all
    # passed it. An allowlist on the first member after `_repo` closes the
    # three direct shapes in one rule; aliases and `getattr` are closed
    # separately below.
    #
    # Aliasing any repository member trips this deliberately. It is rare,
    # and the decision to hold a mutable handle should be visible.
    #
    # `bare` is a property read from the repository's configuration: whether it
    # has a working tree, which decides where its `.mailmap` is read from.
    # `git_dir` is the Git directory's path, read to find a stopped merge or
    # rebase by the files Git leaves there (ADR 0024); nothing is written.
    # `common_dir` is the path the object directory is pinned under. Refs and
    # commits are asked of Git, so `active_branch`, `commit` and `head` are not
    # allowed: GitPython reads ref files, which a reftable repository has none of.
    _READ_ONLY_REPO_MEMBERS = frozenset({"bare", "common_dir", "git", "git_dir", "remotes"})

    def test_only_designated_modules_write_to_disk(self) -> None:
        """A write from the reader or the domain would break the read-only claim.

        This is the structural form of a property `SECURITY.md` states in prose
        and `reveille capabilities` states to any program that asks.
        """
        offenders: list[str] = []
        for module in _modules():
            if _rel(module) in self._MAY_WRITE:
                continue
            for node in ast.walk(_tree(module)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    attr = node.func.attr
                    if attr in self._WRITE_CALLS or (
                        attr in self._AMBIGUOUS_WRITE_CALLS and self._on_fs_module(node.func)
                    ):
                        offenders.append(f"{_rel(module)}:{node.lineno} .{attr}()")
                if isinstance(node, ast.Call):
                    opened = self._opened_for_writing(node)
                    if opened is not None:
                        offenders.append(f"{_rel(module)}:{node.lineno} open(..., {opened!r})")
                    git_command = self._mutating_git_command(node)
                    if git_command is not None:
                        offenders.append(f"{_rel(module)}:{node.lineno} .git.{git_command}()")

        assert not offenders, "filesystem writes outside the permitted modules: " + "; ".join(
            offenders
        )

    def test_only_read_only_repository_members_are_touched(self) -> None:
        """The runtime form of this is in `tests/integration/test_security.py`.

        That one hashes every byte of a repository before and after
        analysis, so it does not care how a write was dispatched -- but it
        only covers the paths a test exercises. This one covers every line
        of the package and only the shapes it knows. Neither is sufficient
        alone, which is why both exist.
        """
        offenders: list[str] = []
        for module in _modules():
            tree = _tree(module)
            aliases = self._repository_aliases(tree)
            for node in ast.walk(tree):
                finding = self._non_read_only_access(node, aliases)
                if finding is not None:
                    offenders.append(f"{_rel(module)}:{node.lineno} {finding}")

        assert not offenders, (
            "repository members touched outside the read-only allowlist: " + "; ".join(offenders)
        )

    @staticmethod
    def _repository_aliases(tree: ast.AST) -> frozenset[str]:
        """Names bound to a repository object or one of its members.

        Only a bare member access counts. `raw_log = self._repo.git.log(...)`
        binds the *result* of a read -- a string -- not a handle, and an
        earlier version of this helper flagged every later use of that
        string. The discriminator is that the assigned value is an
        attribute access, not a call or an expression.
        """
        aliases: set[str] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            if not isinstance(node.value, ast.Attribute):
                continue
            if not ast.unparse(node.value).startswith("self._repo"):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    aliases.add(target.id)
        return frozenset(aliases)

    @staticmethod
    def _repo_member(node: ast.Attribute) -> str | None:
        """Return the member name if `node` is `self._repo.<member>`, else None.

        Resolved structurally rather than by splitting an unparsed chain on
        dots. A chain containing a call or a subscript --
        `self._repo.commit(rev).author`, `self._repo.remotes['origin'].url`
        -- does not split into member names, and an earlier version read
        `commit(rev)` as the member and reported a violation on correct
        code. Walking the tree has no such failure mode, and every
        intermediate attribute is visited in its own right.
        """
        receiver = node.value
        if (
            isinstance(receiver, ast.Attribute)
            and receiver.attr == "_repo"
            and isinstance(receiver.value, ast.Name)
            and receiver.value.id == "self"
        ):
            return node.attr
        return None

    @classmethod
    def _touches_repository(cls, node: ast.AST, aliases: frozenset[str]) -> bool:
        """True if the expression reaches a repository object."""
        if isinstance(node, ast.Name):
            return node.id in aliases
        if isinstance(node, ast.Attribute):
            if node.attr == "_repo":
                return True
            return cls._touches_repository(node.value, aliases)
        if isinstance(node, ast.Subscript):
            return cls._touches_repository(node.value, aliases)
        if isinstance(node, ast.Call):
            return cls._touches_repository(node.func, aliases)
        return False

    @classmethod
    def _non_read_only_access(cls, node: ast.AST, aliases: frozenset[str]) -> str | None:
        """Describe a repository access outside the allowlist, else None."""
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and node.args
            and cls._touches_repository(node.args[0], aliases)
        ):
            return f"getattr({ast.unparse(node.args[0])}, ...) bypasses the allowlist"

        if not isinstance(node, ast.Attribute):
            return None

        if isinstance(node.value, ast.Name) and node.value.id in aliases:
            return f"{node.value.id}.{node.attr} through an alias of self._repo"

        member = cls._repo_member(node)
        if member is not None and member not in cls._READ_ONLY_REPO_MEMBERS:
            return f"self._repo.{member} is not a read-only member"
        return None

    @classmethod
    def _on_fs_module(cls, func: ast.Attribute) -> bool:
        """True if the receiver is `os`, `shutil`, or `os.path`."""
        receiver = func.value
        if isinstance(receiver, ast.Name):
            return receiver.id in cls._FS_MODULES
        if isinstance(receiver, ast.Attribute):
            return receiver.attr in cls._FS_MODULES
        return False

    @staticmethod
    def _opened_for_writing(node: ast.Call) -> str | None:
        """Return the mode if this call opens a file for writing, else None.

        Covers both `open(path, "w")` and `path.open("w")`. Only the builtin
        was checked before, so `Path(...).open("w")` -- which is how
        `render_csv` writes, so not a hypothetical idiom -- went unseen.

        A non-constant mode is reported too. It cannot be shown to be
        read-only, and a guard that assumes the safe case when it cannot tell
        is the failure mode this whole module exists to avoid.
        """
        if isinstance(node.func, ast.Name) and node.func.id == "open":
            positional = node.args[1:2]  # open(file, mode)
        elif (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "open"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
        ):
            return TestFilesystemWrites._os_open_for_writing(node)
        elif isinstance(node.func, ast.Attribute) and node.func.attr == "open":
            positional = node.args[0:1]  # path.open(mode)
        else:
            return None

        mode_node = next(iter(positional), None)
        for keyword in node.keywords:
            if keyword.arg == "mode":
                mode_node = keyword.value

        if mode_node is None:
            return None  # defaults to "r"
        if not (isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str)):
            return "<not a literal>"
        return mode_node.value if any(f in mode_node.value for f in "wax+") else None

    @staticmethod
    def _os_open_for_writing(node: ast.Call) -> str | None:
        """Return the flags if `os.open(path, flags)` can write, else None.

        Flags read as `os.O_*` names joined by `|`, with `getattr(os, "O_*", 0)`
        for a platform's optional ones. A write flag, or anything else, is reported,
        except on `os.devnull`.
        """
        writing = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"}
        target = node.args[0] if node.args else None
        if (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and (target.value.id, target.attr) == ("os", "devnull")
        ):
            return None  # the null device keeps nothing written to it
        names: list[str] = []
        pending = node.args[1:2]
        while pending:
            flag = pending.pop()
            if isinstance(flag, ast.BinOp) and isinstance(flag.op, ast.BitOr):
                pending += [flag.left, flag.right]
            elif isinstance(flag, ast.Attribute) and isinstance(flag.value, ast.Name):
                names.append(flag.attr if flag.value.id == "os" else "<not os>")
            elif (
                isinstance(flag, ast.Call)
                and isinstance(flag.func, ast.Name)
                and flag.func.id == "getattr"
                and isinstance(flag.args[1], ast.Constant)
            ):
                names.append(str(flag.args[1].value))
            else:
                return "<not a literal>"
        if not names or any(n in writing or not n.startswith("O_") for n in names):
            return " | ".join(names) or "<no flags>"
        return None

    @classmethod
    def _executed_subcommand(cls, node: ast.Call) -> str | None:
        """Return the subcommand of `Git().execute(["git", "-C", path, <cmd>, ...])`.

        Returns:
            The subcommand with `-` as `_`; "(not literal)" when it cannot be
            read from the source; None when the call is not this shape.
        """
        func = node.func
        if not (
            isinstance(func, ast.Attribute)
            and func.attr == "execute"
            and isinstance(func.value, ast.Call)
            and isinstance(func.value.func, ast.Name)
            and func.value.func.id == "Git"
        ):
            return None
        if not node.args or not isinstance(node.args[0], ast.List):
            return "(not literal)"
        words = node.args[0].elts
        index = 1  # past "git"
        while index < len(words):
            word = words[index]
            if isinstance(word, ast.Constant) and word.value == "-C":
                index += 2
                continue
            if isinstance(word, ast.Constant) and isinstance(word.value, str):
                return word.value.replace("-", "_")
            return "(not literal)"
        return "(not literal)"

    @classmethod
    def _mutating_git_command(cls, node: ast.Call) -> str | None:
        """Return the subcommand if this Git call is not known to be read-only.

        A Git call is `repo.git.<cmd>()` or, as the reader runs almost every
        command, `self._git(...).<cmd>()`. Matching only the first shape let
        `self._git().gc()` pass.
        """
        func = node.func
        if not isinstance(func, ast.Attribute):
            return None
        executed = cls._executed_subcommand(node)
        if executed is not None:
            return None if executed in cls._READ_ONLY_GIT else executed
        parent = func.value
        through_runner = (
            isinstance(parent, ast.Call)
            and isinstance(parent.func, ast.Attribute)
            and parent.func.attr == "_git"
        )
        if not (through_runner or (isinstance(parent, ast.Attribute) and parent.attr == "git")):
            return None
        if func.attr in cls._READ_ONLY_GIT:
            return None
        read_form = cls._READ_FORMS.get(func.attr)
        literal = [a.value for a in node.args if isinstance(a, ast.Constant)]
        if (
            read_form is not None
            and len(literal) == len(node.args)
            and all(isinstance(a, str) for a in literal)
            and read_form(literal)
        ):
            return None
        return func.attr


@pytest.mark.unit
class TestExitCodeContract:
    """Exit codes are published; only the three defined ones may be used."""

    def test_no_literal_exit_code_is_raised(self) -> None:
        """A bare `typer.Exit(code=3)` would silently widen a public contract.

        The three-way split -- affirmative, negative answer, could not run --
        is what a CI job branches on. A fourth code appearing without a
        decision behind it is a breaking change nobody noticed making.
        """
        cli = _SRC / "cli.py"
        offenders: list[str] = []
        for node in ast.walk(_tree(cli)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name not in ("Exit", "SystemExit", "exit", "_exit"):
                continue
            # Positional as well as keyword. `typer.Exit.__init__` is
            # `(self, code: int = 0)`, so `typer.Exit(3)` sets exit code 3 --
            # and checking only `code=` meant the positional form, plus
            # `raise SystemExit(3)`, `sys.exit(3)` and `os._exit(3)`, all
            # widened a published contract with the guard still green.
            candidates = [*node.args[:1], *(k.value for k in node.keywords if k.arg == "code")]
            for candidate in candidates:
                if isinstance(candidate, ast.Constant) and isinstance(candidate.value, int):
                    offenders.append(
                        f"cli.py:{node.lineno} {name}() raises literal {candidate.value}"
                    )

        assert not offenders, (
            "literal exit codes: "
            + "; ".join(offenders)
            + ". Use an ExitCode member so the published contract stays visible."
        )

    def test_the_exit_code_enum_defines_exactly_the_published_codes(self) -> None:
        """A new member widens the contract as surely as a literal does.

        The literal check above passes for `ExitCode.WEIRD = 4`, because the
        call site looks like every other one. The three-way split is the
        contract, so the enum itself is what must be pinned.
        """
        from reveille.cli import ExitCode

        assert {member.value for member in ExitCode} == {0, 1, 2}


@pytest.mark.unit
class TestConfigurationSurface:
    """`reveille.toml` is the single configuration surface, so it must be whole."""

    # Set from the invocation rather than from a file: the repository path is
    # positional context, and the output path has its own `output` key handled
    # separately by the report-section parser.
    _NOT_FROM_FILE = frozenset({"repo_path"})

    def test_every_config_field_is_reachable_from_toml(self) -> None:
        """A field the file cannot set is a flag pretending to be configuration.

        The docs describe `reveille.toml` as the single configuration surface, so a
        model field that only a CLI flag can set contradicts them. Nothing else
        in the suite notices, because each piece works on its own.
        """
        # Only subscript *assignment targets* count -- `kwargs["field"] = ...`
        # and the loop form `for field in (...): kwargs[field] = ...`.
        #
        # Collecting every string constant in the file, which is what this did,
        # made the check a grep wearing an `ast` costume: a docstring, a
        # documentary constant, a key that was read and then dropped, or a key
        # wired to the wrong field all satisfied it. The middle two are the
        # realistic bug shapes, and it is why this guard could not catch the
        # `[report] format` defect -- it saw `kwargs["output_format"]` assigned
        # and passed, while the value was discarded downstream.
        tree = _tree(_CONFIG_SOURCE)
        assigned, _ = _subscript_assignment_keys(tree)

        # `for field in (...): kwargs[field] = ...` -- resolved only for loops
        # whose body genuinely performs that assignment.
        for node in ast.walk(tree):
            if not isinstance(node, ast.For):
                continue
            _, variables = _subscript_assignment_keys(node)
            for variable in variables:
                assigned.update(_loop_values(node, variable))

        missing = sorted(set(ReportConfig.model_fields) - assigned - self._NOT_FROM_FILE)

        assert not missing, (
            f"ReportConfig fields with no reveille.toml key: {missing}. "
            "Either add a key to config.py's section parsers, or add the field "
            "to _NOT_FROM_FILE with a reason."
        )
