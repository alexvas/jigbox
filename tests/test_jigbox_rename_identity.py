"""Public Jigbox product identity contract (task 2.5).

Every case asserts file presence, mode, metadata or maintained-document content.
No case imports a not-yet-existing module, so each RED failure is an assertion
failure rather than a collection or import error.
"""

from __future__ import annotations

import importlib.util
import os
import stat
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

USER_DOCS = ("README.md", "README.en.md", "README.zh.md")
# Retired product spellings asserted absent from maintained source. These are
# negative-test literals with a per-file justification recorded in the rename
# evidence; they are not supported interfaces.
OLD_PATHS = (
    "docker/docker-constructor.py",
    "docker/constructor_cli.py",
    "docker/versioning/constructor_project.py",
)
OLD_PACKAGE_NAME = 'name = "docker-constructor"'
OLD_LABELS = ("io.docker-constructor.", "com.docker-constructor.")
OLD_VALIDATION_TAG = "docker-constructor-phase5-validation"
OLD_DOC_TOKENS = ("docker-constructor", "pi-cli-pi:latest")

DEVELOPER_DOCS = (
    "docs/development-build-cache-cutover.md",
    "docs/host-build-output.md",
    "docs/python-checks.md",
    "docs/testing.md",
)


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_cli_executable_and_importable_facade_are_jigbox() -> None:
    executable = REPO_ROOT / "docker" / "jigbox.py"
    assert executable.is_file()
    assert stat.S_IMODE(executable.stat().st_mode) & 0o001
    first_line = executable.read_text(encoding="utf-8").splitlines()[0]
    assert first_line.startswith("#!") and "python" in first_line

    assert importlib.util.find_spec("docker.jigbox_cli") is not None
    assert importlib.util.find_spec("docker.constructor_cli") is None
    assert importlib.util.find_spec("docker.versioning.jigbox_project") is not None


def test_old_branded_entry_points_are_absent() -> None:
    for relative in OLD_PATHS:
        assert not (REPO_ROOT / relative).exists(), relative
    assert not any(
        path.name.startswith("test_constructor_")
        for path in (REPO_ROOT / "tests").iterdir()
    )


def test_direct_and_interpreter_invocations_are_equivalent() -> None:
    executable = REPO_ROOT / "docker" / "jigbox.py"
    direct = subprocess.run(
        [os.fspath(executable), "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    interpreter = subprocess.run(
        [sys.executable, os.fspath(executable), "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
        text=True,
    )

    assert direct.returncode == 0, direct.stderr
    assert interpreter.returncode == 0, interpreter.stderr
    assert direct.stdout == interpreter.stdout
    assert "./docker/jigbox.py" in direct.stdout or "jigbox.py" in direct.stdout


def test_package_metadata_names_the_jigbox_project() -> None:
    pyproject = _read("pyproject.toml")

    assert 'name = "jigbox"' in pyproject
    assert OLD_PACKAGE_NAME not in pyproject
    assert 'include = ["docker"]' in pyproject


def test_branded_script_defaults_and_labels_are_jigbox() -> None:
    for relative in (
        "scripts/collect-docker-cancellation-evidence.py",
        "scripts/validate-bound-pi-assembly-execution-phase6-host",
        "scripts/validate-bound-pi-assembly-execution-phase6-registry",
        "scripts/validate-phase5",
    ):
        source = _read(relative)
        assert "jigbox" in source, relative
        for label in OLD_LABELS:
            assert label not in source, f"{relative}: {label}"
    assert "jigbox-phase5-validation:latest" in _read("scripts/validate-phase5")
    assert OLD_VALIDATION_TAG not in _read("scripts/validate-phase5")


def test_maintained_documents_use_the_jigbox_identity() -> None:
    for relative in USER_DOCS:
        text = _read(relative)
        assert "./docker/jigbox.py" in text, relative
        assert "jigbox.toml" in text, relative
        assert "${XDG_CACHE_HOME}/jigbox" in text, relative
        for token in OLD_DOC_TOKENS:
            assert token not in text, f"{relative}: {token}"


def test_maintained_developer_documents_match_the_mapping() -> None:
    for relative in DEVELOPER_DOCS:
        text = _read(relative)
        for token in OLD_DOC_TOKENS:
            assert token not in text, f"{relative}: {token}"
    assert "jigbox" in _read("docs/development-build-cache-cutover.md")


def test_root_templates_and_lint_config_use_jigbox_terminology() -> None:
    env_example = _read(".env.example")
    assert "jigbox.toml" in env_example
    assert "./docker/jigbox.py" in env_example
    assert "docker-constructor" not in env_example

    hadolint = _read(".hadolint.yaml")
    assert "constructor" not in hadolint
    for rule in ("DL3006", "DL3008", "DL4006", "SC1091"):
        assert rule in hadolint, rule
    for variable in ("DEV_UID", "DEV_GID", "CHOWN_WORK_ON_START", "WORKSPACE_ROOT"):
        assert variable in env_example, variable
