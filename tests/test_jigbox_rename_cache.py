"""Jigbox default cache identity and unchanged explicit override (task 2.3).

Cases assert the resolver contract only; no legacy cache directory is read,
created, chmod'ed or deleted.  ``~/.cache`` paths below are synthetic ``Path``
values, never the invoking user's real storage.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from docker.versioning import cache_storage
from docker.versioning.build_cache import resolve_build_cache_root
from docker.versioning.cache_storage import CacheStorageError
from docker.versioning.project_state import resolve_project_state

# Preserved legacy cache spellings: the rename must never read, migrate or
# select either of these historical roots.
LEGACY_HTTP_ROOT = "pi-cli"
LEGACY_CHECKOUT_ROOT = "docker-constructor"


def test_default_root_uses_the_jigbox_child_under_absolute_xdg() -> None:
    resolved = cache_storage.resolve_default_root("/xdg/cache", home=Path("/home/u"))

    assert resolved == Path("/xdg/cache/jigbox")


def test_default_root_falls_back_for_absent_or_relative_xdg() -> None:
    home = Path("/home/u")

    for value in (None, "", "relative/cache", "x"):
        assert cache_storage.resolve_default_root(value, home=home) == Path(
            "/home/u/.cache/jigbox"
        )


def test_xdg_rejection_guidance_names_a_jigbox_child() -> None:
    with pytest.raises(CacheStorageError) as failure:
        cache_storage.resolve_local_root(
            "/xdg/cache", xdg_cache_home="/xdg/cache", home=Path("/home/u")
        )

    assert "/xdg/cache/jigbox-custom" in str(failure.value)


def test_explicit_override_bytes_are_used_unchanged() -> None:
    resolved = cache_storage.resolve_effective_root(
        "/maintained/author/cache-directory",
        xdg_cache_home="/xdg/cache",
        home=Path("/home/u"),
    )

    assert resolved == Path("/maintained/author/cache-directory")


def test_legacy_roots_are_never_selected_by_default() -> None:
    home = Path("/home/u")
    resolved = cache_storage.resolve_default_root(None, home=home)

    assert resolved != home / ".cache" / LEGACY_CHECKOUT_ROOT
    assert LEGACY_HTTP_ROOT not in resolved.parts
    assert cache_storage.resolve_default_root("/xdg/cache", home=home) != (
        Path("/xdg/cache") / LEGACY_HTTP_ROOT
    )


def test_http_and_runtime_artifact_children_live_under_the_jigbox_root(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    cache_root = tmp_path / "cache"

    state = resolve_project_state(project, cache_root=cache_root, create=False)

    assert state.cache_root == cache_root
    assert state.project_path == project.resolve()
    assert state.namespace.name.startswith(f"{project.name}-")
    assert state.build_artifacts_root == state.namespace / "build-artifacts"
    assert state.runtime_root == state.namespace / "runtime"
    assert (cache_root / "projects").exists() is False


def test_namespace_identity_is_the_canonical_project_path_not_a_workspace(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    first_workspace = tmp_path / "workspace-one"
    second_workspace = tmp_path / "deeper" / "workspace-two"
    first_workspace.mkdir()
    second_workspace.mkdir(parents=True)
    cache_root = tmp_path / "cache"

    primary = resolve_build_cache_root(project, cache_root=str(cache_root))
    with_extra = resolve_build_cache_root(project, cache_root=str(cache_root))
    workspace_namespace = resolve_build_cache_root(
        first_workspace, cache_root=str(cache_root)
    )

    assert primary == with_extra
    assert workspace_namespace != primary
    assert cache_root / "projects" in primary.parents
    assert primary.parent.name.startswith(f"{project.name}-")
    assert str(second_workspace) not in str(primary)
