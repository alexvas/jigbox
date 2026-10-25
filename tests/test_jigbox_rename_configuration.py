"""Fixed Jigbox configuration names and the absence of old-name discovery.

Rename plan task 2.1.  Every case asserts the required new path/name contract
through the existing executable API, so each failure before the cutover is an
assertion failure rather than an import or collection failure.
"""

from __future__ import annotations

from pathlib import Path

from docker.jigbox_cli import main
from docker.versioning.jigbox_project import resolve_jigbox_project
from docker.versioning.local_project_configuration import (
    LOCAL_COMPANION_BASENAME,
    load_optional_local_project_configuration,
    resolve_local_companion_path,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

# Intentional pre-cutover literals: this module proves the old generation is
# absent and never used as a fallback. They are negative-test fixtures, not
# supported product interfaces.
OLD_REVIEWED = "docker-constructor.toml"
OLD_LOCAL = "docker-constructor.local.toml"
OLD_LOCAL_EXAMPLE = "docker-constructor.local.example.toml"

REVIEWED_DOCUMENT = """schema = 1

[build.stages.base.node]
tag = "24.18.0-trixie-slim"
node_version = "24.18.0"
npm_version = "11.16.0"
digest = "sha256:ae91dcc111a68c9d2d81ff2a17bda61be126426176fde6fe7d08ab13b7f50573"

[build.stages.base.node.source]
type = "docker-registry"
registry = "docker.io"
repository = "library/node"

[build.stages.base.node.update]
provider = "docker-registry"
stable_only = true
track = "tag-digest"
"""


def test_reviewed_and_local_basenames_are_jigbox(tmp_path: Path) -> None:
    project = resolve_jigbox_project(tmp_path)

    assert project.inventory.name == "jigbox.toml"
    assert project.local_config.name == "jigbox.local.toml"
    assert LOCAL_COMPANION_BASENAME == "jigbox.local.toml"
    assert (
        resolve_local_companion_path(Path("/selected/project/jigbox.toml")).as_posix()
        == "/selected/project/jigbox.local.toml"
    )


def test_reviewed_project_files_are_absent_under_old_names() -> None:
    assert (REPO_ROOT / "jigbox.toml").is_file()
    assert (REPO_ROOT / "jigbox.local.example.toml").is_file()
    assert not (REPO_ROOT / OLD_REVIEWED).exists()
    assert not (REPO_ROOT / OLD_LOCAL_EXAMPLE).exists()


def test_old_only_reviewed_document_is_rejected_without_reading_it(
    tmp_path: Path, capsys
) -> None:
    (tmp_path / OLD_REVIEWED).write_text(REVIEWED_DOCUMENT, encoding="utf-8")

    status = main(["--project-directory", str(tmp_path), "validate"])
    reported = capsys.readouterr()

    assert status == 3, reported.out + reported.err
    assert "jigbox.toml" in reported.out + reported.err


def test_old_only_reviewed_document_leaves_no_new_name_lookup_fallback(
    tmp_path: Path,
) -> None:
    (tmp_path / OLD_REVIEWED).write_text(REVIEWED_DOCUMENT, encoding="utf-8")

    project = resolve_jigbox_project(tmp_path)

    assert project.inventory.parent == tmp_path.resolve()
    assert not project.inventory.exists()
    assert not project.local_config.exists()


def test_ancestor_and_installation_directories_are_never_searched(
    tmp_path: Path,
) -> None:
    nested = tmp_path / "project" / "subdirectory"
    nested.mkdir(parents=True)
    (tmp_path / OLD_REVIEWED).write_text(REVIEWED_DOCUMENT, encoding="utf-8")
    (tmp_path / OLD_LOCAL).write_text(
        '[output]\nhost_heartbeat = "off"\n', encoding="utf-8"
    )
    project = resolve_jigbox_project(nested)

    assert project.inventory == nested.resolve() / "jigbox.toml"
    assert not project.inventory.exists()
    assert (
        resolve_local_companion_path(project.inventory)
        == nested.resolve() / "jigbox.local.toml"
    )


def test_both_configuration_generations_resolve_only_new_names(
    tmp_path: Path,
) -> None:
    (tmp_path / "jigbox.local.toml").write_text(
        '[output]\nhost_heartbeat = "lines"\n', encoding="utf-8"
    )
    (tmp_path / OLD_LOCAL).write_text(
        '[output]\nhost_heartbeat = "off"\n', encoding="utf-8"
    )

    local = load_optional_local_project_configuration(tmp_path / "jigbox.toml")

    assert local.output.host_heartbeat == "lines"


def test_local_companion_is_absent_by_default_without_creation(tmp_path: Path) -> None:
    local = load_optional_local_project_configuration(tmp_path / "jigbox.toml")

    assert local.output.host_heartbeat == "interactive"
    assert not (tmp_path / "jigbox.local.toml").exists()
    assert not (tmp_path / OLD_LOCAL).exists()
