"""Stale-brand and object-terminology enforcement for the Jigbox cutover.

Two independent rules run over the maintained source scope:

1. **No stale product brand.**  The retired project, configuration, executable,
   module, test-prefix, path, image, context, label, environment-prefix, and
   symbol spellings must not appear in production source, CI, Docker inputs,
   root templates, maintained developer documentation, host ``scripts``, or
   tests.
2. **No bare product word.**  ``constructor``/``Constructor`` is retired product
   prose; it survives only as ordinary object-construction terminology, an
   explicitly preserved legacy spelling, or a quotation of un-synced upstream
   specification text.

Both exception tables are closed and per-file: every entry carries a written
justification and must still be exercised, so an entry cannot go stale and a new
occurrence cannot appear silently.  Historical ``openspec/`` and the ephemeral
``docs/verification/`` tree are outside the enforced scope; they are updated by
their own rename tasks.
"""

from __future__ import annotations

import functools
import importlib
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

ENFORCED_ROOTS = ("docker", "tests", "scripts", "docs", ".github")
ENFORCED_FILES = (
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    ".env.example",
    ".hadolint.yaml",
    "pyproject.toml",
    "uv.lock",
    "ruff.toml",
    "README.md",
    "README.en.md",
    "README.zh.md",
    "AGENTS.md",
)
EXCLUDED_PREFIXES = (
    "openspec/",
    "docs/verification/",
    "tests/fixtures/",
    "tests/data/",
)
#: ``openspec/`` is rewritten by the rename tasks themselves, ``docs/verification/``
#: is an ephemeral evidence tree with its own confinement contract, and
#: ``tests/fixtures``/``tests/data`` hold generated inventories plus hand-checked
#: quotations of specification text that follow the pending main-spec sync.

STALE_BRAND_TOKENS = (
    "docker-constructor",
    "docker_constructor",
    "pi-cli-pi",
    "pi-cli/versioning",
    "/run/pi-cli",
    "/usr/local/lib/pi-cli",
    "constructor-artifacts",
    "CONSTRUCTOR_",
    "ConstructorProject",
    "constructor_cli",
    "constructor_project",
    "test_constructor_",
    "io.docker-constructor.",
    "com.docker-constructor.",
    "pi-cli",
)

#: Narrow negative fixtures and un-synced specification quotations, never a
#: supported interface.  Path -> (permitted tokens, justification).
BRAND_EXCEPTIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "tests/enforcement/test_product_naming.py": (
        STALE_BRAND_TOKENS,
        "This contract must name every retired spelling it forbids.",
    ),
    "tests/test_jigbox_cross_consumer_cache.py": (
        ("pi-cli",),
        "Legacy XDG cache spelling kept as a negative fixture: the cutover must "
        "never read or migrate it.",
    ),
    "tests/test_version_cache.py": (
        ("pi-cli",),
        "Legacy XDG cache spelling kept as a negative fixture: the cutover must "
        "never read or migrate it.",
    ),
    "tests/test_jigbox_rename_configuration.py": (
        ("docker-constructor",),
        "Task 2.1 guard: old configuration basenames are literal fixtures "
        "proving absence and the absence of any lookup fallback.",
    ),
    "tests/test_jigbox_rename_cache.py": (
        ("docker-constructor", "pi-cli"),
        "Task 2.3 guard: legacy checkout-cache directory and legacy XDG "
        "spelling must stay untouched, unreadable, and un-migrated.",
    ),
    "tests/test_jigbox_rename_identity.py": (
        (
            "docker-constructor",
            "pi-cli",
            "pi-cli-pi",
            "constructor_cli",
            "constructor_project",
            "test_constructor_",
            "io.docker-constructor.",
            "com.docker-constructor.",
        ),
        "Task 2.5 guard: retired executable, module, test-prefix, package, "
        "image, and label spellings are absence fixtures.",
    ),
    "tests/test_jigbox_rename_runtime.py": (
        (
            "docker-constructor",
            "pi-cli",
            "pi-cli-pi",
            "/run/pi-cli",
            "/usr/local/lib/pi-cli",
            "constructor-artifacts",
        ),
        "Task 2.4 guard: retired runtime, image, layout, context, and legacy "
        "cache spellings are absence fixtures.",
    ),
    "tests/test_jigbox_cache_documentation.py": (
        ("pi-cli", "pi-cli/versioning"),
        "Pre-existing contract: the legacy cache spelling may appear only as an "
        "explicitly preserved path.",
    ),
}

WORD_PATTERN = re.compile(r"\bconstructors?\b", re.IGNORECASE)

#: Path -> justification for every permitted bare-word occurrence.
WORD_EXCEPTIONS: dict[str, str] = {
    "AGENTS.md": "Object terminology: initializer arguments and inputs of a filesystem "
    "owner, not product identity.",
    "tests/enforcement/test_product_naming.py": "This contract names the retired word it forbids.",
    "docker/filesystem/streams.py": "Object terminology: a failed stream initializer never grants release "
    "authority over a caller-owned descriptor.",
    "docker/npm_environment/streaming.py": "Object terminology: reader/initializer cleanup of the streaming "
    "assembler's own resources.",
    "docker/runtime_installer.py": "Object terminology: an omitted initializer argument on a value object.",
    "docker/versioning/diagnostic_recognition.py": "Object terminology: the closed set of diagnostic initializer forms.",
    "docker/versioning/rendering.py": "Object terminology: DTO initializers are intentionally closed.",
    "tests/enforcement/test_descriptor_close_convergence.py": "Object terminology: shared-owner initializer call sites in the AST "
    "convergence scan.",
    "tests/enforcement/test_filesystem_convergence.py": "Object terminology: a local variable naming an initializer function "
    "node in the AST scan.",
    "tests/test_jigbox_build_cache_state_lifecycle.py": "Object terminology: the public initializer of a value object.",
    "tests/test_ownership_cutover_phase5.py": "Pending-sync coupling: quotations of un-synced main-specification "
    "requirement titles and obligation text.",
    "tests/test_process_strict_actions_and_reporting.py": "Object terminology: initializer rejection is a separate case from "
    "runtime rejection.",
    "tests/test_transactions_phase5a_typed_preservation.py": "Object terminology: typed-wrapper initializer call aggregation in the "
    "AST leak scan.",
    "tests/test_transactions_phase6_project_metadata.py": "Object terminology: the public initializer of a shared owner.",
    "tests/test_transactions_phase7_runtime_facade.py": "Object terminology: retained initializer keyword-argument seams.",
    "tests/test_jigbox_rename_cache.py": "Meta comment naming the preserved legacy spellings.",
    "tests/test_jigbox_rename_configuration.py": "Meta comment naming the pre-cutover configuration generation.",
    "tests/test_jigbox_rename_identity.py": "Meta comment naming the retired spellings held as absence fixtures.",
    "tests/test_jigbox_rename_runtime.py": "Meta comment naming the retired spellings held as absence fixtures.",
}


@functools.lru_cache(maxsize=1)
def _enforced_paths() -> tuple[Path, ...]:
    paths: list[Path] = []
    for relative in ENFORCED_FILES:
        path = REPO_ROOT / relative
        if path.is_file():
            paths.append(path)
    for relative in ENFORCED_ROOTS:
        for path in sorted((REPO_ROOT / relative).rglob("*")):
            if not path.is_file():
                continue
            repo_relative = path.relative_to(REPO_ROOT).as_posix()
            if repo_relative.startswith(EXCLUDED_PREFIXES):
                continue
            if "/__pycache__/" in repo_relative or repo_relative.endswith(".pyc"):
                continue
            paths.append(path)
    return tuple(paths)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError, OSError:
        return None


def test_no_stale_product_brand_names_in_maintained_source() -> None:
    findings: list[str] = []
    for path in _enforced_paths():
        text = _read(path)
        if text is None:
            continue
        relative = path.relative_to(REPO_ROOT).as_posix()
        allowed = set(BRAND_EXCEPTIONS.get(relative, ((), ""))[0])
        for number, line in enumerate(text.splitlines(), start=1):
            for token in STALE_BRAND_TOKENS:
                if token in line and token not in allowed:
                    findings.append(
                        f"{relative}:{number} {token!r}: {line.strip()[:120]}"
                    )
    assert findings == [], "stale product brand leaked:\n" + "\n".join(findings)


def test_bare_constructor_word_only_in_documented_object_terminology() -> None:
    findings: list[str] = []
    for path in _enforced_paths():
        text = _read(path)
        if text is None:
            continue
        relative = path.relative_to(REPO_ROOT).as_posix()
        if relative in WORD_EXCEPTIONS:
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if WORD_PATTERN.search(line):
                findings.append(f"{relative}:{number}: {line.strip()[:120]}")
    assert findings == [], "retired product word survived:\n" + "\n".join(findings)


def test_brand_exception_table_is_exercised_and_non_stale() -> None:
    for relative, (tokens, reason) in BRAND_EXCEPTIONS.items():
        path = REPO_ROOT / relative
        assert path.is_file(), f"brand exception names a missing file: {relative}"
        assert reason.strip(), f"brand exception lacks a justification: {relative}"
        text = _read(path) or ""
        for token in tokens:
            assert token in text, (
                f"brand exception is stale: {relative} lacks {token!r}"
            )


def test_word_exception_table_is_exercised_and_non_stale() -> None:
    for relative, reason in WORD_EXCEPTIONS.items():
        path = REPO_ROOT / relative
        assert path.is_file(), f"word exception names a missing file: {relative}"
        assert reason.strip(), f"word exception lacks a justification: {relative}"
        assert WORD_PATTERN.search(_read(path) or ""), (
            f"word exception is stale: {relative} has no bare-word match"
        )


def test_exception_tables_are_narrow_and_inside_the_enforced_scope() -> None:
    enforced = {path.relative_to(REPO_ROOT).as_posix() for path in _enforced_paths()}
    exceptions = set(BRAND_EXCEPTIONS) | set(WORD_EXCEPTIONS)
    assert exceptions <= enforced, (
        f"exceptions outside scope: {sorted(exceptions - enforced)}"
    )
    assert len(exceptions) * 10 < len(enforced), (
        "the exception set grew past a narrow allowance"
    )


def test_retired_product_module_and_test_identities_are_absent() -> None:
    for name in ("constructor_cli", "constructor_project", "docker-constructor"):
        assert not (REPO_ROOT / "docker" / f"{name}.py").exists()
        assert not (REPO_ROOT / "docker" / "versioning" / f"{name}.py").exists()
    assert not any(
        path.name.startswith("test_constructor_")
        for path in (REPO_ROOT / "tests").iterdir()
    )


def test_renamed_product_modules_are_importable() -> None:
    for module_name in ("docker.jigbox_cli", "docker.versioning.jigbox_project"):
        assert importlib.import_module(module_name) is not None
    assert any(
        path.name.startswith("test_jigbox_") for path in (REPO_ROOT / "tests").iterdir()
    )
