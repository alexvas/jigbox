"""New-name and private-evidence build-context privacy contracts (rename task 2.2).

Every payload here is synthetic: a generated configuration string, a generated
baseline byte string and a generated log line.  No repository-local private
companion, baseline or log bytes are read, hashed or published.  The generic
``docs/verification`` subtree protection exercised here is already implemented;
these cases retain that regression and add the new reviewed/local document names
plus the authoritative-source overwrite guards.
"""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

import pytest

from docker.versioning import rendering
from docker.versioning.build_context_confinement import (
    ConfinementError,
    confinement_ignore_rules,
    plan_build_context_confinement,
)
from docker.versioning.rendering import EffectiveInventoryOutputError

REPO_ROOT = Path(__file__).resolve().parents[1]

REVIEWED_NAME = "jigbox.toml"
LOCAL_NAME = "jigbox.local.toml"
SYNTHETIC_REVIEWED = "schema = 1\n# synthetic reviewed document\n"
SYNTHETIC_LOCAL = '[cache]\ndir = "/synthetic/absolute/cache"\n'
SYNTHETIC_BASELINE = b"synthetic baseline bytes\n"
SYNTHETIC_LOG = b"synthetic complete diagnostic log line\n"

_VERIFICATION_PAYLOADS = (
    "docs/verification/unrelated-change-name/summary.md",
    "docs/verification/another-change/p4.md",
    "docs/verification/rename-project-to-jigbox/p2.md",
    "docs/verification/change-a/evidence/local-companion.baseline",
    "docs/verification/change-a/evidence/complete-step-log.txt",
    "docs/verification/change-b/summary-not-in-evidence.md",
    "docs/verification/change-c/totally-future-payload-name.json",
)


def _docker_match(pattern: str, relative: str) -> bool:
    """Approximate Docker's context matcher for the patterns used here."""
    return any(
        fnmatch.fnmatch(str(entry), pattern.rstrip("/"))
        for entry in (Path(relative), *Path(relative).parents)
        if str(entry) != "."
    )


def _docker_ignored(patterns: list[str], relative: str) -> bool:
    """Docker ignore semantics: the last matching pattern wins."""
    ignored = False
    for line in patterns:
        pattern = line.strip()
        if not pattern or pattern.startswith("#"):
            continue
        negate = pattern.startswith("!")
        if negate:
            pattern = pattern[1:]
        if _docker_match(pattern, relative):
            ignored = not negate
    return ignored


def _synthetic_project(project: Path) -> None:
    """Create a synthetic project containing generated payloads only."""
    evidence = project / "docs" / "verification" / "change-a" / "evidence"
    evidence.mkdir(parents=True)
    (project / "docs" / "verification" / "change-b").mkdir(parents=True)
    (project / "docs" / "verification" / "change-c").mkdir(parents=True)
    (project / REVIEWED_NAME).write_text(SYNTHETIC_REVIEWED, encoding="utf-8")
    (project / LOCAL_NAME).write_text(SYNTHETIC_LOCAL, encoding="utf-8")
    (project / "Dockerfile").write_text("FROM scratch\nCOPY . /ctx\n", encoding="utf-8")
    (project / ".dockerignore").write_text(".git\n", encoding="utf-8")
    (evidence / "local-companion.baseline").write_bytes(SYNTHETIC_BASELINE)
    (evidence / "complete-step-log.txt").write_bytes(SYNTHETIC_LOG)
    (
        project / "docs" / "verification" / "change-b" / "summary-not-in-evidence.md"
    ).write_text("# synthetic summary\n", encoding="utf-8")
    (
        project
        / "docs"
        / "verification"
        / "change-c"
        / "totally-future-payload-name.json"
    ).write_text('{"synthetic": true}\n', encoding="utf-8")


def _confined_targets(context: Path, *, prefix: str = "") -> tuple[str, ...]:
    """Every synthetic document and evidence payload inside one context."""
    return tuple(
        f"{prefix}{name}"
        for name in (
            REVIEWED_NAME,
            LOCAL_NAME,
            *_VERIFICATION_PAYLOADS,
        )
    )


def test_repository_ignore_files_protect_the_new_document_names() -> None:
    dockerignore = (REPO_ROOT / ".dockerignore").read_text().splitlines()
    assert REVIEWED_NAME in dockerignore
    assert LOCAL_NAME in dockerignore
    assert "docs/verification/" in dockerignore

    ignored = subprocess.run(
        ["git", "check-ignore", "-v", "--", LOCAL_NAME],
        cwd=REPO_ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert ignored.returncode == 0, ignored.stdout + ignored.stderr


def test_generic_verification_tree_stays_ignored_without_a_nested_guard() -> None:
    for payload in (
        "docs/verification/rename-project-to-jigbox/p2.md",
        "docs/verification/future-change/summary.md",
        "docs/verification/future-change/evidence/future-payload.log",
    ):
        ignored = subprocess.run(
            ["git", "check-ignore", "-v", "--", payload],
            cwd=REPO_ROOT,
            capture_output=True,
            check=False,
            text=True,
        )
        assert ignored.returncode == 0, payload


def test_default_repository_context_forces_the_generic_entries() -> None:
    plan = plan_build_context_confinement(
        inventory_path=REPO_ROOT / REVIEWED_NAME, context=None, dockerfile=None
    )

    assert set(plan.relative_documents) >= {
        "docs/verification",
        REVIEWED_NAME,
        LOCAL_NAME,
    }
    assert "rename-project-to-jigbox" not in plan.relative_documents[0]


def test_wildcard_copy_cannot_reach_new_names_or_evidence(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _synthetic_project(project)

    plan = plan_build_context_confinement(
        inventory_path=project / REVIEWED_NAME, context=None, dockerfile=None
    )
    rules = list(confinement_ignore_rules(plan))

    for target in _confined_targets(project):
        assert _docker_ignored(rules, target), target


def test_later_reinclusion_and_dockerfile_specific_precedence_keep_exclusion(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _synthetic_project(project)
    (project / ".dockerignore").write_text(
        "!docs/verification/**\n!docs/verification/change-a/evidence/*\n"
        f"!{REVIEWED_NAME}\n!{LOCAL_NAME}\n",
        encoding="utf-8",
    )
    (project / "Dockerfile.dockerignore").write_text(
        "!docs/verification/change-a/evidence/local-companion.baseline\n",
        encoding="utf-8",
    )

    plan = plan_build_context_confinement(
        inventory_path=project / REVIEWED_NAME, context=None, dockerfile=None
    )
    rules = list(confinement_ignore_rules(plan))

    for target in _confined_targets(project):
        assert _docker_ignored(rules, target), target


def test_ancestor_context_keeps_the_verification_subtree_confined(
    tmp_path: Path,
) -> None:
    root = tmp_path / "checkout"
    project = root / "nested" / "project"
    _synthetic_project(project)
    (root / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")

    plan = plan_build_context_confinement(
        inventory_path=project / REVIEWED_NAME, context=str(root), dockerfile=None
    )
    rules = list(confinement_ignore_rules(plan))

    for target in _confined_targets(project, prefix="nested/project/"):
        assert _docker_ignored(rules, target), target


def test_context_rooted_inside_verification_fails_closed(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _synthetic_project(project)
    inside = project / "docs" / "verification" / "some-change"

    with pytest.raises(ConfinementError):
        plan_build_context_confinement(
            inventory_path=project / REVIEWED_NAME,
            context=str(inside),
            dockerfile=None,
        )


def test_authoritative_reviewed_document_cannot_be_overwritten_by_output(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _synthetic_project(project)

    for candidate in ("jigbox.toml", "./jigbox.toml"):
        with pytest.raises(EffectiveInventoryOutputError):
            rendering._validate_inventory_output(project, candidate)
    with pytest.raises(ValueError):
        rendering._validate_projection_host_path(
            "/selected/project/runtime/jigbox.toml", "/selected/project/runtime"
        )


def test_planning_needs_no_verification_payload_access(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _synthetic_project(project)
    unreadable = (
        project / "docs" / "verification" / "change-a" / "evidence" / "payload.log"
    )
    unreadable.write_bytes(SYNTHETIC_LOG)
    unreadable.chmod(0o000)

    plan = plan_build_context_confinement(
        inventory_path=project / REVIEWED_NAME, context=None, dockerfile=None
    )

    assert "docs/verification" in plan.relative_documents
    assert _docker_ignored(
        list(confinement_ignore_rules(plan)),
        "docs/verification/change-a/evidence/payload.log",
    )
