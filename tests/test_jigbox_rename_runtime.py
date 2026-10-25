"""Runtime and image contract identities after the rename (task 2.4).

The cases assert the agreed literal runtime contracts in the owning production
sources and the unchanged upstream Pi identity.  Every import here is executable
before the cutover, so each RED failure is an assertion failure.
"""

from __future__ import annotations

import re
from pathlib import Path

from docker.launcher import allocate_pi_name

REPO_ROOT = Path(__file__).resolve().parents[1]

RUNTIME_PROJECTION = "/run/jigbox/jigbox.runtime.toml"
ARTIFACT_ROOT = "/run/jigbox/runtime-artifacts"
IMAGE = "jigbox:latest"
NAMED_CONTEXT = "jigbox-artifacts"
PYTHON_PREFIX = "/usr/local/lib/jigbox"

# Retired product spellings: asserting their absence is the contract, so they
# are kept as literal negative fixtures here.
OLD_PROJECTION = "/run/pi-cli/docker-constructor.runtime.toml"
OLD_ARTIFACT_ROOT = "/run/pi-cli/runtime-artifacts"
OLD_IMAGE = "pi-cli-pi:latest"
OLD_CONTEXT = "constructor-artifacts"
OLD_PREFIX = "/usr/local/lib/pi-cli"
OLD_RUNTIME_BASENAME = "docker-constructor.runtime."
OLD_EFFECTIVE_BASENAME = "docker-constructor.build.effective.toml"

RUNTIME_SOURCES = (
    "docker/launcher.py",
    "docker/entrypoint.sh",
    "docker/runtime_installer.py",
    "docker/versioning/rendering.py",
    "docker/versioning/runtime_verification.py",
    "docker/verify-runtime.sh",
)

CONTEXT_SOURCES = ("Dockerfile", "docker/versioning/rendering.py")

PI_PATHS = ("/opt/pi", "/home/dev/.pi")


class _Inspector:
    """Minimal container-name inspector for the ``pi-N`` allocation contract."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self._names = names

    def list_names(self) -> list[str]:
        return list(self._names)


def _source(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_runtime_mount_and_projection_paths_are_jigbox() -> None:
    for relative in RUNTIME_SOURCES:
        source = _source(relative)
        if OLD_PROJECTION in source or OLD_ARTIFACT_ROOT in source:
            raise AssertionError(f"{relative} still names an old runtime mount path")
    combined = "".join(_source(relative) for relative in RUNTIME_SOURCES)
    assert RUNTIME_PROJECTION in combined
    assert ARTIFACT_ROOT in combined


def test_generated_projection_basenames_are_jigbox() -> None:
    generated = _source("docker/versioning/effective.py")
    assert "jigbox.runtime." in generated
    assert OLD_RUNTIME_BASENAME not in generated
    effective = _source("docker/versioning/effective.py")
    rendering = _source("docker/versioning/rendering.py")
    assert "jigbox.build.effective.toml" in rendering
    assert OLD_EFFECTIVE_BASENAME not in rendering
    assert OLD_EFFECTIVE_BASENAME not in effective


def test_default_image_reference_is_jigbox() -> None:
    for relative in (
        "docker/versioning/build_orchestration.py",
        "docker/jigbox_cli.py",
        "docker/launcher.py",
        "docker/verify-runtime.sh",
    ):
        source = _source(relative)
        assert OLD_IMAGE not in source, relative
    assert IMAGE in _source("docker/versioning/build_orchestration.py")


def test_image_python_layout_and_named_context_are_jigbox() -> None:
    dockerfile = _source("Dockerfile")
    assert f"COPY --from={NAMED_CONTEXT} " in dockerfile
    assert OLD_CONTEXT not in dockerfile
    assert f"{PYTHON_PREFIX}/docker/" in dockerfile
    assert OLD_PREFIX not in dockerfile
    assert OLD_PREFIX not in _source("docker/verify-runtime.sh")
    assert NAMED_CONTEXT in _source("docker/versioning/rendering.py")
    assert OLD_CONTEXT not in _source("docker/versioning/rendering.py")


def test_upstream_pi_paths_and_container_allocation_are_unchanged() -> None:
    launcher = _source("docker/launcher.py")
    sources = "".join(
        _source(relative)
        for relative in (
            "Dockerfile",
            "docker/entrypoint.sh",
            "docker/verify-pi.mjs",
            "docker/runtime_installer.py",
            "docker/versioning/pi_consumer.py",
            "docker/versioning/rendering.py",
        )
    )
    for path in PI_PATHS:
        assert path in sources, path

    assert allocate_pi_name(_Inspector(())) == "pi-1"
    assert allocate_pi_name(_Inspector(("pi-1", "pi-2"))) == "pi-3"
    assert allocate_pi_name(_Inspector(("pi-2",))) == "pi-1"
    assert re.search(r'return f"pi-\{n\}"', launcher)
    assert 'name.startswith("pi-")' in launcher
