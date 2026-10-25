#!/usr/bin/env python3
"""Host acceptance runner for the Jigbox rename (change task 2.22).

One invocation performs host preflight, then the mandated acceptance sequence,
and writes a private bundle (``summary.md``, ``results.json``, complete per-step
logs) into a fresh author-supplied output directory.  Every subprocess is
coordinated through :class:`docker.process.OwnedProcess` with a launch-selected
:class:`~docker.process.StopPolicy`, and every descriptor or fd-owning stream is
released through exactly one ``docker.filesystem`` owner.

The module is import-safe: importing performs no acceptance action, and every
externally visible effect is reachable only through :func:`run_acceptance`.
Unit tests inject the command executor, the confinement provider and the source
fingerprint, so no unit test requires Docker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

# Direct execution puts scripts/, not the repository root, on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docker.filesystem.cleanup import CleanupFailures
from docker.filesystem.descriptors import OwnedDescriptor
from docker.filesystem.operations import PosixDescriptorOps
from docker.process import (
    CleanupIncomplete,
    OwnedProcess,
    ProcessStream,
    StopPolicy,
    StopStage,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

IMAGE = "jigbox:latest"
REVIEWED_INVENTORY = "jigbox.toml"
PRIVATE_COMPANION = "jigbox.local.toml"
VERIFICATION_DIRECTORY = Path("docs") / "verification"
RUNTIME_ROOT = "/run/jigbox"
DOCUMENTATION_DIRECTORY = "docs"
PYTHON_MINOR = (3, 14)
REVIEWED_NODE_VERSION = "24.18.0"
REVIEWED_NPM_VERSION = "11.16.0"
HADOLINT_IMAGE = (
    "hadolint/hadolint@sha256:27173fe25e062448490a32de410c08491c626a0bef360aa2ce5d5"
    "bdd9384b50d"
)
BUNDLE_DIRECTORY_MODE = 0o700
BUNDLE_FILE_MODE = 0o600

#: Ordering and dependency skeleton.  A step runs only when every listed
#: predecessor succeeded; otherwise it is recorded as ``not-run`` with a reason.
STEPS = (
    ("check-green", ()),
    ("dockerfile", ("check-green",)),
    ("configuration", ("dockerfile",)),
    ("build", ("configuration",)),
    ("launch", ("build",)),
    ("mounts", ("launch",)),
    ("image-import", ("launch",)),
    ("verification", ("mounts", "image-import")),
)
STEP_ORDER = tuple(name for name, _ in STEPS)
STEP_PREREQUISITES = {name: predecessors for name, predecessors in STEPS}

#: Bounded wall-clock limits per step (seconds).
STEP_DEADLINES = {
    "check-green": 3600.0,
    "dockerfile": 600.0,
    "configuration": 120.0,
    "build": 3600.0,
    "launch": 1860.0,
    "mounts": 120.0,
    "image-import": 300.0,
    "verification": 900.0,
    "preflight": 60.0,
}
STEP_GRACE = {
    name: min(60.0, max(5.0, deadline * 0.1))
    for name, deadline in STEP_DEADLINES.items()
}


class AcceptanceArgumentError(ValueError):
    """The runner invocation lacks a required explicit absolute input."""


class ConfinementUnavailable(RuntimeError):
    """Private-evidence confinement is missing, failed, or unverifiable."""


@dataclass(frozen=True)
class Options:
    """Explicit absolute acceptance inputs required of the author."""

    workspace: Path
    extra_workspace: Path
    pi_home: Path
    output_dir: Path


@dataclass(frozen=True)
class CommandOutcome:
    """Observed child status plus the owning process's cleanup observation."""

    returncode: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool
    clean: bool
    failures: tuple[BaseException, ...] = ()


@dataclass(frozen=True)
class ConfinementProof:
    """Sanitized identity of one verified build-context confinement plan."""

    context: str
    dockerfile: str
    protected: tuple[str, ...]
    seed_rules: tuple[str, ...]


@dataclass(frozen=True)
class Prerequisite:
    """One host prerequisite probe with its reviewed expectation."""

    name: str
    argv: tuple[str, ...]
    expected: tuple[str, ...] = ()
    hint: str = ""


@dataclass(frozen=True)
class PrerequisiteItem:
    name: str
    ok: bool
    reason: str = ""
    observed: str = ""
    reviewed: str = ""


@dataclass(frozen=True)
class PreflightResult:
    items: tuple[PrerequisiteItem, ...]
    proof: ConfinementProof | None = None

    @property
    def ok(self) -> bool:
        return all(item.ok for item in self.items)


@dataclass
class StepRecord:
    name: str
    status: str = "not-run"
    returncode: int | None = None
    reason: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    observations: dict[str, object] = field(default_factory=dict)
    log: str = ""

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "status": self.status,
            "returncode": self.returncode,
            "reason": self.reason,
            "counts": dict(self.counts),
            "observations": dict(self.observations),
            "log": self.log,
        }
        return payload


PASSED = re.compile(r"(?P<count>\d+) passed")
SKIPPED = re.compile(r"(?P<count>\d+) skipped")
WARNINGS = re.compile(r"(?P<count>\d+) warnings?")
FAILED = re.compile(r"(?P<count>\d+) (?:failed|errors?)")
IMAGE_ID_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


# ── documented command forms ───────────────────────────────────


def venv_python(repository_root: Path) -> str:
    return str(Path(repository_root) / ".venv" / "bin" / "python")


def check_green_command() -> tuple[str, ...]:
    """Bare gate invocation: the runner forwards no arguments or scope."""
    return ("scripts/check-green",)


def check_dockerfile_command() -> tuple[str, ...]:
    return ("scripts/check-dockerfile",)


def build_command(*, repository_root: Path, image: str = IMAGE) -> tuple[str, ...]:
    return (
        "docker",
        "build",
        "--file",
        "Dockerfile",
        "--tag",
        image,
        ".",
    )


def image_identity_command(image: str = IMAGE) -> tuple[str, ...]:
    return ("docker", "images", "--no-trunc", "--format", "{{.ID}}", image)


def validation_command(repository_root: Path) -> tuple[str, ...]:
    return (
        venv_python(Path(repository_root)),
        "docker/jigbox.py",
        "--project-directory",
        str(repository_root),
        "validate",
    )


def launch_command(
    *,
    repository_root: Path,
    image: str = IMAGE,
    workspace: Path,
    extra_workspace: Path,
    acceptance_home: Path,
    container_seconds: int = 1800,
    invocation: str = "",
) -> tuple[str, ...]:
    """Finite noninteractive facade launch inside the acceptance home."""
    return (
        "env",
        f"HOME={acceptance_home}",
        venv_python(Path(repository_root)),
        "docker/jigbox.py",
        "--project-directory",
        str(repository_root),
        "--output",
        "json",
        "run",
        "--image",
        image,
        "--workspace",
        str(workspace),
        "--extra-workspace",
        str(extra_workspace),
        "--no-tty",
        "--no-interactive",
        "sh",
        "-c",
        f"trap 'exit 0' TERM INT; sleep {container_seconds} & wait",
        invocation,
    )


def container_names_command() -> tuple[str, ...]:
    """Read-only discovery; ownership requires the exact invocation command."""
    return ("docker", "ps", "--no-trunc", "--quiet")


def mount_inspection_command(container: str) -> tuple[str, ...]:
    return ("docker", "inspect", container)


def stop_container_command(container: str) -> tuple[str, ...]:
    return ("docker", "stop", "--time", "20", container)


def image_import_command(image: str = IMAGE) -> tuple[str, ...]:
    """Import the CLI from inside the image with no source checkout mounted."""
    return (
        "docker",
        "run",
        "--rm",
        "--entrypoint",
        "python3",
        image,
        "-c",
        "import sys; sys.path.insert(0, '/usr/local/lib/jigbox'); "
        "import docker.runtime_installer, docker.filesystem.descriptors; "
        "assert docker.runtime_installer.__file__.startswith('/usr/local/lib/jigbox/'); "
        "assert docker.filesystem.descriptors.__file__.startswith('/usr/local/lib/jigbox/')",
    )


def runtime_verification_command(
    repository_root: Path, *, image: str, container: str, runtime_projection: Path
) -> tuple[str, ...]:
    return (
        venv_python(Path(repository_root)),
        "docker/jigbox.py",
        "--project-directory",
        str(repository_root),
        "--output",
        "json",
        "verify",
        "--image",
        image,
        "--container",
        container,
        "--runtime-projection",
        str(runtime_projection),
    )


def prerequisite_commands(repository_root: Path) -> tuple[Prerequisite, ...]:
    """Every host prerequisite probe, in required-check order."""
    root = Path(repository_root)
    python = venv_python(root)
    return (
        Prerequisite("venv-python", ()),
        Prerequisite(
            "python-version",
            (python, "--version"),
            expected=(f"{'.'.join(str(part) for part in PYTHON_MINOR)}",),
            hint=f"documented interpreter is Python {'.'.join(str(p) for p in PYTHON_MINOR)}",
        ),
        Prerequisite(
            "pytest-xdist",
            (python, "-c", "import pytest, xdist"),
            hint="pytest and xdist must import through the bootstrap interpreter",
        ),
        Prerequisite("ruff", (python, "-m", "ruff", "--version"), hint="Ruff"),
        Prerequisite("ty", (python, "-m", "ty", "--version"), hint="ty"),
        Prerequisite(
            "node",
            ("node", "--version"),
            expected=(REVIEWED_NODE_VERSION,),
            hint=f"reviewed Node version is {REVIEWED_NODE_VERSION}",
        ),
        Prerequisite(
            "npm",
            ("npm", "--version"),
            expected=(REVIEWED_NPM_VERSION,),
            hint=f"reviewed npm version is {REVIEWED_NPM_VERSION}",
        ),
        Prerequisite(
            "docker",
            ("docker", "version", "--format", "{{.Server.Version}}"),
            hint="Docker client and daemon access is required",
        ),
        Prerequisite(
            "hadolint-image",
            ("docker", "image", "inspect", HADOLINT_IMAGE),
            hint=(
                "scripts/check-dockerfile needs its pinned Hadolint image locally "
                "or retrievable; no host Hadolint binary is required"
            ),
        ),
    )


# ── explicit acceptance inputs ────────────────────────────────


def _absolute(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise AcceptanceArgumentError(f"{value!r} must be an absolute path")
    return path


def parse_options(argv: Sequence[str]) -> Options:
    parser = argparse.ArgumentParser(
        prog="scripts/verify-jigbox-rename",
        description=(
            "Run the Jigbox rename host acceptance sequence and write a private "
            "evidence bundle. Every acceptance path is explicit and absolute."
        ),
    )
    parser.add_argument("--workspace", required=True, metavar="PATH")
    parser.add_argument("--extra-workspace", required=True, metavar="PATH")
    parser.add_argument("--pi-home", required=True, metavar="PATH")
    parser.add_argument("--output-dir", required=True, metavar="PATH")
    try:
        namespace = parser.parse_args(list(argv))
    except SystemExit as exit_request:
        if exit_request.code == 0:  # ``--help`` was requested
            raise
        raise AcceptanceArgumentError(
            "--workspace, --extra-workspace, --pi-home and --output-dir are "
            "required absolute paths"
        ) from exit_request
    return Options(
        workspace=_absolute(namespace.workspace),
        extra_workspace=_absolute(namespace.extra_workspace),
        pi_home=_absolute(namespace.pi_home),
        output_dir=_absolute(namespace.output_dir),
    )


def _paths_overlap(first: Path, second: Path) -> bool:
    """Compare canonical paths for equality or containment in either direction."""
    return first.is_relative_to(second) or second.is_relative_to(first)


def input_problems(options: Options) -> tuple[str, ...]:
    """Report every acceptance input that cannot be used as given."""
    problems: list[str] = []
    for name in ("workspace", "extra_workspace", "pi_home", "output_dir"):
        value = getattr(options, name)
        if not value.is_absolute():
            problems.append(f"{name} must be absolute: {value}")
    try:
        workspace = options.workspace.resolve()
        extra = options.extra_workspace.resolve()
        pi_home = options.pi_home.resolve()
        acceptance_home = options.pi_home.parent.resolve()
        output = options.output_dir.resolve()
    except (OSError, RuntimeError) as error:
        problems.append(
            f"acceptance paths could not be resolved: {type(error).__name__}"
        )
        return tuple(problems)
    if _paths_overlap(workspace, extra):
        problems.append("--workspace and --extra-workspace must not overlap")
    if options.pi_home.name != ".pi":
        problems.append(f"--pi-home must name a .pi directory: {options.pi_home}")
    for name, mounted in (("workspace", workspace), ("extra-workspace", extra)):
        if _paths_overlap(mounted, pi_home):
            problems.append(f"--{name} and --pi-home must not overlap")
        if mounted.is_relative_to(acceptance_home):
            problems.append(f"--{name} must not live inside the acceptance home")
    for name, mounted in (
        ("workspace", workspace),
        ("extra-workspace", extra),
        ("pi-home", pi_home),
    ):
        if _paths_overlap(output, mounted):
            problems.append(f"--output-dir and --{name} must not overlap")
    if options.output_dir.exists():
        problems.append(
            f"--output-dir must not exist; each run needs a fresh destination: "
            f"{options.output_dir}"
        )
    for path in (workspace, extra, options.pi_home):
        if not path.is_dir():
            problems.append(f"{path} must be an existing directory")
    return tuple(problems)


# ── filesystem ownership: one named owner per acquisition ────────────────


def _write_all(descriptor: int, payload: bytes) -> None:
    """Write every byte of *payload* through one already-owned descriptor."""
    remaining = memoryview(payload)
    while remaining:
        written = os.write(descriptor, remaining)
        if written <= 0:
            raise OSError("acceptance evidence write made no progress")
        remaining = remaining[written:]


def _finish(failures: CleanupFailures, primary: BaseException | None) -> None:
    """Apply cleanup precedence exactly once."""
    ordinary = failures.complete()
    if primary is not None:
        raise primary
    if ordinary is not None:
        raise ordinary


def with_owned(
    specifications: Sequence[tuple[Path, int]],
    action: Callable[[Sequence[OwnedDescriptor]], object],
    *,
    ops: object | None = None,
) -> object:
    """Own every listed file for one action and release each exactly once.

    Labels and flags are prepared before any acquisition.  An active operation
    failure outranks an ordinary close failure, which is attached as a
    secondary diagnostic; a close interruption outranks the operation.  A
    second ``close()`` on an owner issues no second OS operation.
    """
    operations = PosixDescriptorOps() if ops is None else ops
    prepared = [
        (
            str(path),
            flags | os.O_CLOEXEC | os.O_NOFOLLOW,
            f"rename acceptance file {Path(path).name}",
        )
        for path, flags in specifications
    ]
    owners: list[OwnedDescriptor | None] = [None] * len(prepared)
    primary: BaseException | None = None
    result: object = None
    try:
        for index, (path, flags, label) in enumerate(prepared):
            owners[index] = OwnedDescriptor(
                operations,
                operations.openat(None, path, flags, BUNDLE_FILE_MODE),
                label=label,
            )
        result = action([owner for owner in owners if owner is not None])
    except BaseException as error:  # cleanup precedence is the contract
        primary = error
    failures = CleanupFailures(primary)
    for owner in owners:
        if owner is not None:
            failures.run(owner.close, ordinary=(OSError,))
    _finish(failures, primary)
    return result


def read_bytes(path: Path, *, ops: object | None = None) -> bytes:
    """Read one file through a single :class:`OwnedDescriptor` owner."""

    def read(owners: Sequence[OwnedDescriptor]) -> bytes:
        chunks: list[bytes] = []
        while chunk := os.read(owners[0].fd, 65536):
            chunks.append(chunk)
        return b"".join(chunks)

    return with_owned([(path, os.O_RDONLY)], read, ops=ops)  # type: ignore[return-value]


def write_bytes(path: Path, payload: bytes, *, ops: object | None = None) -> None:
    """Replace one file's bytes through a single owner, never a second close."""

    def write(owners: Sequence[OwnedDescriptor]) -> None:
        remaining = memoryview(payload)
        while remaining:
            count = os.write(owners[0].fd, remaining)
            if count <= 0:
                raise OSError("acceptance evidence write made no progress")
            remaining = remaining[count:]

    with_owned([(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)], write, ops=ops)


def append_bytes(path: Path, payload: bytes, *, ops: object | None = None) -> None:
    """Append one chunk to an already-owned log through its sole owner."""

    def append(owners: Sequence[OwnedDescriptor]) -> None:
        remaining = memoryview(payload)
        while remaining:
            count = os.write(owners[0].fd, remaining)
            if count <= 0:
                raise OSError("acceptance log write made no progress")
            remaining = remaining[count:]

    with_owned([(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)], append, ops=ops)


def make_output_directory(path: Path) -> None:
    """Create the private bundle root exactly once with its final mode."""
    path.mkdir(mode=BUNDLE_DIRECTORY_MODE)
    os.chmod(path, BUNDLE_DIRECTORY_MODE)


# ── subprocess coordination ────────────────────────────────────


def shutdown_policy(grace_seconds: float) -> StopPolicy:
    """One total shutdown budget with a local-cleanup reserve."""
    terminate = max(1.0, grace_seconds * 0.4)
    kill = max(0.5, grace_seconds * 0.3)
    reserve = grace_seconds - terminate - kill
    if reserve <= 0:
        kill = max(0.1, grace_seconds * 0.25)
        terminate = max(0.1, grace_seconds * 0.45)
        reserve = grace_seconds - terminate - kill
    return StopPolicy(
        stages=(
            StopStage(terminate, wait_child=True),
            StopStage(kill, wait_child=True),
        ),
        local_cleanup_seconds=reserve,
        drain=True,
    )


def run_command(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    deadline_seconds: float,
    grace_seconds: float,
    log_path: Path | None = None,
    environment: dict[str, str] | None = None,
    factory: Callable[..., object] = subprocess.Popen,
    capture_limit: int = 4 * 1024 * 1024,
    log_header: str = "",
) -> CommandOutcome:
    """Run one child through :meth:`OwnedProcess.launch` and persist its pipes.

    The child's captured pipes stay owned by the :class:`OwnedProcess` owner;
    when ``log_path`` is given it has exactly one :class:`OwnedDescriptor` owner
    for the whole step.  A non-zero child status is data, never an exception,
    while incomplete cleanup is reported through ``clean``/``failures`` so a
    caller can never mistake it for success.
    """
    popen_kwargs: dict[str, object] = {}
    if cwd is not None:
        popen_kwargs["cwd"] = str(cwd)
    if environment is not None:
        popen_kwargs["env"] = dict(environment)
    chunks: dict[ProcessStream, list[bytes]] = {
        ProcessStream.STDOUT: [],
        ProcessStream.STDERR: [],
    }
    stream_failures: list[BaseException] = []

    def execute(log_owner: OwnedDescriptor | None) -> CommandOutcome:
        def persist(stream: ProcessStream, chunk: bytes) -> None:
            chunks[stream].append(chunk)
            if log_owner is None:
                return
            try:
                _write_all(log_owner.fd, chunk)
            except BaseException as error:  # reported as a step failure
                stream_failures.append(error)

        primary: BaseException | None = None
        result = None
        owner: OwnedProcess | None = None
        if log_owner is not None and log_header:
            _write_all(log_owner.fd, log_header.encode("utf-8"))
        try:
            owner = OwnedProcess.launch(
                [str(part) for part in argv],
                grace_seconds=grace_seconds,
                deadline_seconds=deadline_seconds,
                capture_limit=capture_limit,
                factory=factory,
                popen_kwargs=popen_kwargs,
                stop_policy=shutdown_policy(grace_seconds),
            )
            result = owner.stream(persist)
        except BaseException as error:  # incomplete cleanup is an observation
            primary = error
        cleanup = owner.cleanup_status if owner is not None else None
        incomplete = primary is not None and isinstance(primary, CleanupIncomplete)
        failures: list[BaseException] = list(stream_failures)
        if primary is not None and not incomplete:
            failures.append(primary)
        if cleanup is not None:
            failures.extend(info.error for info in cleanup.failures if info.error)
        # Any recorded cleanup failure — including a sole pipe-close failure —
        # keeps the step non-clean even when the child itself settled.
        clean = bool(
            cleanup is not None
            and cleanup.complete
            and not cleanup.failures
            and not stream_failures
            and not incomplete
            and primary is None
        )
        returncode = getattr(result, "returncode", None)
        if returncode is None and owner is not None:
            returncode = owner.returncode
        return CommandOutcome(
            returncode=returncode,
            stdout=b"".join(chunks[ProcessStream.STDOUT]),
            stderr=b"".join(chunks[ProcessStream.STDERR]),
            timed_out=bool(getattr(result, "timed_out", False)),
            clean=clean,
            failures=tuple(failures),
        )

    if log_path is None:
        return execute(None)
    # One log owner for the whole step: acquired before the child, released
    # exactly once after the process owner settled.
    owners = with_owned(
        [(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)],
        lambda acquired: (execute(acquired[0]), acquired[0].fd),
    )
    assert isinstance(owners, tuple)
    return owners[0]


# ── maintained-source identity ────────────────────────────────

FINGERPRINT_ROOTS = (
    "docker",
    "scripts",
    "tests",
    ".github",
)
FINGERPRINT_FILES = (
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    ".env.example",
    ".hadolint.yaml",
    "pyproject.toml",
    "README.md",
    "README.en.md",
    "README.zh.md",
    "AGENTS.md",
    REVIEWED_INVENTORY,
    "jigbox.local.example.toml",
)
FINGERPRINT_EXCLUDED_PREFIXES = (
    "openspec/",
    f"{DOCUMENTATION_DIRECTORY}/verification/",
    f"{DOCUMENTATION_DIRECTORY}/research/",
    ".venv/",
    ".git/",
    ".pi/",
)
FINGERPRINT_EXCLUDED_NAMES = (PRIVATE_COMPANION,)


def fingerprint_paths(root: Path) -> tuple[Path, ...]:
    """Deterministic maintained-source selection: planning and evidence stay out."""
    root = Path(root)
    selected: list[Path] = []
    for relative in FINGERPRINT_FILES:
        path = root / relative
        if path.is_file():
            selected.append(path)
    for relative in FINGERPRINT_ROOTS:
        directory = root / relative
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            entry = path.relative_to(root).as_posix()
            if _fingerprint_excluded(entry):
                continue
            selected.append(path)
    docs = root / DOCUMENTATION_DIRECTORY
    if docs.is_dir():
        for path in sorted(docs.rglob("*")):
            if not path.is_file():
                continue
            entry = path.relative_to(root).as_posix()
            if _fingerprint_excluded(entry):
                continue
            selected.append(path)
    return tuple(selected)


def _fingerprint_excluded(entry: str) -> bool:
    if entry.startswith(FINGERPRINT_EXCLUDED_PREFIXES):
        return True
    if Path(entry).name in FINGERPRINT_EXCLUDED_NAMES:
        return True
    if "__pycache__" in Path(entry).parts or entry.endswith(".pyc"):
        return True
    return False


def compute_source_fingerprint(root: Path) -> tuple[str, int, int]:
    """Return ``(digest, file count, manifest bytes)`` for maintained source."""
    root = Path(root)
    records: list[str] = []
    for path in fingerprint_paths(root):
        try:
            payload = read_bytes(path)
        except OSError:
            continue
        mode = path.stat().st_mode
        executable = "1" if mode & 0o111 else "0"
        records.append(
            "\t".join(
                (
                    path.relative_to(root).as_posix(),
                    executable,
                    hashlib.sha256(payload).hexdigest(),
                )
            )
        )
    body = "\n".join(records)
    return (
        f"sha256:{hashlib.sha256(body.encode('utf-8')).hexdigest()}",
        len(records),
        len(body.encode("utf-8")),
    )


# ── private-evidence confinement prerequisite ────────────────────────────


def prove_confinement(repository_root: Path) -> ConfinementProof:
    """Re-derive 2.7's production build-context confinement for this candidate."""
    from docker.versioning.build_context_confinement import (
        plan_build_context_confinement,
    )

    root = Path(repository_root)
    inventory = root / REVIEWED_INVENTORY
    if not inventory.is_file():
        raise ConfinementUnavailable("reviewed inventory is missing")
    try:
        plan = plan_build_context_confinement(
            inventory_path=inventory, context=None, dockerfile=None
        )
    except Exception as error:  # sanitized: no payload or private bytes
        raise ConfinementUnavailable(
            "build-context confinement could not be planned"
        ) from error
    if not plan.active:
        raise ConfinementUnavailable("no protected project entry is confined")
    verification = VERIFICATION_DIRECTORY.as_posix()
    if not any(verification in entry for entry in plan.relative_documents):
        raise ConfinementUnavailable("the private evidence subtree is not confined")
    return ConfinementProof(
        context=str(plan.context),
        dockerfile=str(plan.dockerfile_requested or (root / "Dockerfile")),
        protected=plan.relative_documents,
        seed_rules=plan.seed_rules,
    )


def proof_identity(proof: ConfinementProof | None) -> tuple[str, ...] | None:
    if proof is None:
        return None
    return (
        proof.context,
        proof.dockerfile,
        *proof.protected,
        "--",
        *proof.seed_rules,
    )


def _confinement_item(
    confinement: Callable[[Path], ConfinementProof | None], root: Path
) -> tuple[PrerequisiteItem, ConfinementProof | None]:
    name = "verification-confinement"
    try:
        proof = confinement(root)
    except ConfinementUnavailable as error:
        return PrerequisiteItem(name, False, reason=str(error)), None
    except Exception as error:  # unverifiable is a failed prerequisite
        return (
            PrerequisiteItem(
                name,
                False,
                reason=f"private-evidence confinement failed: {type(error).__name__}",
            ),
            None,
        )
    if proof is None:
        return (
            PrerequisiteItem(
                name, False, reason="private-evidence confinement is missing"
            ),
            None,
        )
    return (
        PrerequisiteItem(
            name,
            True,
            observed=proof.context,
            reviewed=f"{len(proof.protected)} protected entries",
        ),
        proof,
    )


def _version_token(text: str) -> str:
    match = re.search(r"\d+(?:\.\d+)+|\d+", text)
    return match.group(0) if match else ""


def _version_matches(observed: str, expected: tuple[str, ...]) -> bool:
    token = _version_token(observed)
    if not token:
        return False
    for wanted in expected:
        wanted = wanted.lstrip("vV")
        if token == wanted or token.startswith(f"{wanted}."):
            return True
    return False


# ── host preflight ──────────────────────────────────────────────────────


def run_preflight(
    *,
    repository_root: Path,
    run: Callable[..., CommandOutcome],
    environ: dict[str, str] | None = None,
    confinement: Callable[[Path], ConfinementProof | None] = prove_confinement,
) -> PreflightResult:
    """Check every prerequisite before any acceptance check or image build."""
    root = Path(repository_root)
    environment = dict(environ if environ is not None else os.environ)
    items: list[PrerequisiteItem] = []
    interpreter = Path(venv_python(root))
    usable = interpreter.is_file() and os.access(interpreter, os.X_OK)
    if usable:
        items.append(PrerequisiteItem("venv-python", True, observed=str(interpreter)))
    else:
        items.append(
            PrerequisiteItem(
                "venv-python",
                False,
                reason=(
                    f"{interpreter} is missing or not executable; the documented "
                    "bootstrap interpreter is required (no auto-install)"
                ),
            )
        )
    for prerequisite in prerequisite_commands(root):
        if prerequisite.name == "venv-python":
            continue
        if (
            not usable
            and prerequisite.argv
            and prerequisite.argv[0] == str(interpreter)
        ):
            items.append(
                PrerequisiteItem(
                    prerequisite.name,
                    False,
                    reason="not-run: the bootstrap interpreter is unavailable",
                )
            )
            continue
        outcome = run(
            prerequisite.argv,
            cwd=root,
            deadline_seconds=STEP_DEADLINES["preflight"],
            grace_seconds=STEP_GRACE["preflight"],
            environment=environment,
        )
        observed = outcome.stdout.decode("utf-8", "replace").strip()
        if not outcome.clean:
            items.append(
                PrerequisiteItem(
                    prerequisite.name,
                    False,
                    reason="prerequisite check cleanup was incomplete",
                    observed=observed,
                )
            )
            continue
        if outcome.returncode != 0:
            items.append(
                PrerequisiteItem(
                    prerequisite.name,
                    False,
                    reason=(
                        f"{prerequisite.name} is unavailable "
                        f"(status {outcome.returncode}): "
                        f"{outcome.stderr.decode('utf-8', 'replace').strip() or prerequisite.hint}"
                    ),
                    observed=observed,
                )
            )
            continue
        if prerequisite.expected and not _version_matches(
            observed, prerequisite.expected
        ):
            items.append(
                PrerequisiteItem(
                    prerequisite.name,
                    False,
                    reason=(
                        f"{prerequisite.name} version {observed!r} does not match "
                        f"the reviewed value; {prerequisite.hint}"
                    ),
                    observed=observed,
                    reviewed=",".join(prerequisite.expected),
                )
            )
            continue
        items.append(
            PrerequisiteItem(
                prerequisite.name,
                True,
                observed=observed,
                reviewed=",".join(prerequisite.expected),
            )
        )
    confinement_item, proof = _confinement_item(confinement, root)
    items.append(confinement_item)
    return PreflightResult(tuple(items), proof)


# ── acceptance sequence ──────────────────────────────────────────────────


@dataclass
class AcceptanceContext:
    """Mutable state for one acceptance run, with one owner per acquisition."""

    options: Options
    run: Callable[..., CommandOutcome]
    root: Path
    environment: dict[str, str]
    records: dict[str, StepRecord]
    logs: Path
    image_id: str = ""
    image_tag: str = IMAGE
    container: str = ""
    invocation: str = field(
        default_factory=lambda: "jigbox-acceptance-" + uuid.uuid4().hex
    )
    launch_thread: threading.Thread | None = None
    launch_outcome: CommandOutcome | None = None
    launch_error: BaseException | None = None
    runtime_projection: Path | None = None
    launch_argv: tuple[str, ...] = ()
    cleanup_started: bool = False

    def log_path(self, name: str) -> Path:
        return self.logs / f"{name}.log"

    def execute(
        self,
        name: str,
        argv: Sequence[str],
        *,
        log_suffix: str = "",
        timeout: float | None = None,
    ) -> CommandOutcome:
        """Run one step command and persist its complete log."""
        parts = [str(part) for part in argv]
        log = self.log_path(
            name + log_suffix + ("-" + uuid.uuid4().hex if log_suffix else "")
        )
        outcome = self.run(
            parts,
            cwd=self.root,
            deadline_seconds=timeout if timeout is not None else STEP_DEADLINES[name],
            grace_seconds=STEP_GRACE[name],
            log_path=log,
            environment=self.environment,
        )
        header = f"# step {name}\n# command: {' '.join(parts)}\n"
        footer = (
            f"\n# status={outcome.returncode} clean={outcome.clean} "
            f"timed_out={outcome.timed_out} failures={len(outcome.failures)}\n"
        )
        if outcome.failures:
            footer += "".join(
                f"# cleanup failure: {type(error).__name__}: {error}\n"
                for error in outcome.failures
            )
        if log.is_file():
            append_bytes(log, footer.encode("utf-8"))
        else:
            write_bytes(
                log,
                (
                    f"{header}{outcome.stdout.decode('utf-8', 'replace')}"
                    f"{outcome.stderr.decode('utf-8', 'replace')}{footer}"
                ).encode("utf-8"),
            )
        record = self.records[name]
        record.returncode = outcome.returncode
        record.log = str(log.relative_to(self.options.output_dir))
        return outcome

    def fail(self, name: str, reason: str, returncode: int | None = None) -> None:
        record = self.records[name]
        record.status = "failed"
        record.reason = reason
        record.returncode = returncode if returncode not in (None, 0) else 1

    def succeed(self, name: str, outcome: CommandOutcome, reason: str = "") -> None:
        record = self.records[name]
        record.status = "failed" if outcome.returncode != 0 else "ok"
        record.reason = reason or (
            "" if outcome.returncode == 0 else f"status {outcome.returncode}"
        )

    def counts(
        self, name: str, outcome: CommandOutcome, *, required: bool = True
    ) -> bool:
        """Record result counts; only the gate step requires parseable totals."""
        text = outcome.stdout.decode("utf-8", "replace") + outcome.stderr.decode(
            "utf-8", "replace"
        )
        found: dict[str, int] = {}
        for label, pattern in (
            ("passed", PASSED),
            ("skipped", SKIPPED),
            ("failed", FAILED),
            ("warnings", WARNINGS),
        ):
            match = pattern.search(text)
            if match:
                found[label] = int(match.group("count"))
        self.records[name].counts = found
        if not found and not required:
            return True
        if not found:
            self.fail(name, "result counts could not be parsed from the step output")
            return False
        return True


def _step_check_green(context: AcceptanceContext) -> None:
    name = "check-green"
    outcome = context.execute(name, check_green_command())
    if not outcome.clean:
        context.fail(name, "check-green process cleanup was incomplete")
        return
    if not context.counts(name, outcome):
        return
    if outcome.timed_out:
        context.fail(name, "check-green exceeded its bound")
        return
    context.succeed(name, outcome)


def _step_dockerfile(context: AcceptanceContext) -> None:
    name = "dockerfile"
    outcome = context.execute(name, check_dockerfile_command())
    if not outcome.clean:
        context.fail(name, "Dockerfile check process cleanup was incomplete")
        return
    context.counts(name, outcome, required=False)
    context.succeed(name, outcome)


def _step_configuration(context: AcceptanceContext) -> None:
    name = "configuration"
    outcome = context.execute(name, validation_command(context.root))
    if not outcome.clean:
        context.fail(name, "configuration validation cleanup was incomplete")
        return
    context.counts(name, outcome, required=False)
    context.succeed(name, outcome)


def _image_identity(context: AcceptanceContext, name: str) -> str:
    outcome = context.execute(name, image_identity_command(context.image_tag))
    text = outcome.stdout.decode("utf-8", "replace").strip()
    match = IMAGE_ID_PATTERN.search(text)
    if outcome.returncode != 0 or not outcome.clean or match is None:
        return ""
    return match.group(0)


def _step_build(context: AcceptanceContext) -> None:
    name = "build"
    outcome = context.execute(name, build_command(repository_root=context.root))
    if not outcome.clean:
        context.fail(name, "image build process cleanup was incomplete")
        return
    if outcome.returncode != 0:
        context.fail(name, f"image build failed with status {outcome.returncode}")
        return
    identity = _image_identity(context, name)
    if not identity:
        context.fail(name, "built image identity is unavailable")
        return
    context.image_id = identity
    context.records[name].status = "ok"
    context.records[name].observations["image_id"] = identity


def _step_launch(context: AcceptanceContext, proof: ConfinementProof | None) -> None:
    name = "launch"
    identity = _image_identity(context, name)
    if not identity:
        context.fail(name, "image identity could not be re-read before launch")
        return
    if identity != context.image_id:
        context.fail(
            name,
            "the image tag no longer names the image this run built; launch is "
            "bound to the recorded image identity",
        )
        return
    options = context.options
    context.environment["HOME"] = str(options.pi_home.parent)
    launch = launch_command(
        repository_root=context.root,
        image=context.image_id,
        workspace=options.workspace,
        extra_workspace=options.extra_workspace,
        acceptance_home=options.pi_home.parent,
        invocation=context.invocation,
    )
    context.launch_argv = launch

    def foreground() -> None:
        try:
            context.launch_outcome = context.execute(
                name, launch, log_suffix="-foreground"
            )
        except BaseException as error:
            context.launch_error = error

    context.launch_thread = threading.Thread(target=foreground, name=context.invocation)
    context.launch_thread.start()
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        listing = context.execute(
            name, container_names_command(), log_suffix="-discovery", timeout=10.0
        )
        if listing.returncode != 0 or not listing.clean or listing.timed_out:
            context.fail(name, "container discovery failed")
            return
        for candidate in listing.stdout.decode("utf-8", "replace").splitlines():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if not re.fullmatch(r"[0-9a-f]{64}", candidate):
                continue
            observed = context.execute(
                name,
                mount_inspection_command(candidate),
                log_suffix="-discovery",
                timeout=min(10.0, remaining),
            )
            data = _inspection(observed)
            if data is None or data.get("Config", {}).get("Cmd") != list(launch[-4:]):
                continue
            if data.get("Id") != candidate or data.get("Image") != context.image_id:
                context.fail(name, "invocation container image identity does not match")
                return
            context.container = candidate
            if not data.get("State", {}).get("Running"):
                context.fail(name, "invocation container is not running")
                return
            context.records[name].observations.update(
                container=candidate,
                image_id=identity,
                confined_context=proof.context if proof is not None else "",
            )
            context.records[name].status = "ok"
            return
        if not context.launch_thread.is_alive():
            context.fail(name, "facade exited before its live container was identified")
            return
        time.sleep(0.05)
    context.fail(name, "invocation container readiness deadline exceeded")


def _inspection(outcome: CommandOutcome) -> dict | None:
    if outcome.returncode != 0 or not outcome.clean or outcome.timed_out:
        return None
    try:
        data = json.loads(outcome.stdout)
    except ValueError, UnicodeError:
        return None
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
        return None
    return data[0]


def _regular_file(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def _step_mounts(context: AcceptanceContext) -> None:
    name = "mounts"
    outcome = context.execute(name, mount_inspection_command(context.container))
    record = context.records[name]
    data = _inspection(outcome)
    if (
        data is None
        or data.get("Id") != context.container
        or data.get("Image") != context.image_id
        or data.get("State", {}).get("Running") is not True
        or data.get("Config", {}).get("WorkingDir") != str(context.options.workspace)
    ):
        context.fail(name, "live container identity or working directory is incorrect")
        return
    mounts = data.get("Mounts")
    if not isinstance(mounts, list) or not all(
        isinstance(item, dict) for item in mounts
    ):
        context.fail(name, "mount inspection output is not a mount list")
        return
    expected = {
        str(context.options.workspace): str(context.options.workspace),
        str(context.options.extra_workspace): str(context.options.extra_workspace),
        "/home/dev/.pi": str(context.options.pi_home),
    }
    destinations = [item.get("Destination") for item in mounts]
    if len(set(destinations)) != len(destinations):
        context.fail(name, "duplicate mount destinations")
        return
    projection = None
    artifacts = []
    for item in mounts:
        destination, source = item.get("Destination"), item.get("Source")
        if (
            item.get("Type") != "bind"
            or not isinstance(source, str)
            or source
            in (
                str(context.root / REVIEWED_INVENTORY),
                str(context.root / PRIVATE_COMPANION),
            )
        ):
            context.fail(name, "unexpected non-bind mount")
            return
        if destination in expected:
            if source != expected[destination] or item.get("RW") is not True:
                context.fail(name, "workspace or dedicated Pi-home mount is incorrect")
                return
        elif destination == RUNTIME_ROOT + "/jigbox.runtime.toml":
            if item.get("RW") is not False or not _regular_file(Path(source)):
                context.fail(
                    name, "runtime projection must be an individual read-only file"
                )
                return
            projection = Path(source)
        elif isinstance(destination, str) and destination.startswith(
            RUNTIME_ROOT + "/runtime-artifacts/"
        ):
            child = destination.removeprefix(RUNTIME_ROOT + "/runtime-artifacts/")
            if (
                not child
                or "/" in child
                or child in (".", "..")
                or item.get("RW") is not False
                or not _regular_file(Path(source))
            ):
                context.fail(
                    name, "runtime artifact must be an individual read-only file"
                )
                return
            artifacts.append(source)
        elif destination == "/etc/ssl/certs/ca-certificates.crt":
            if (
                source != str(context.root / ".docker-local/corporate-ca-bundle.crt")
                or item.get("RW") is not False
                or not _regular_file(Path(source))
            ):
                context.fail(name, "corporate trust mount is incorrect")
                return
        else:
            # Closed mount set excludes cache roots, reviewed/local documents,
            # parent directories and any unrelated host state.
            context.fail(
                name, "unexpected host mount (cache roots and documents are forbidden)"
            )
            return
    if not set(expected).issubset(destinations) or projection is None or not artifacts:
        context.fail(
            name, "required workspace, Pi-home, projection or artifact mount is missing"
        )
        return
    context.runtime_projection = projection
    record.observations.update(
        primary_bound=True,
        extra_bound=True,
        pi_home_bound=True,
        runtime_read_only=True,
        artifact_count=len(artifacts),
    )
    record.status = "ok"


def _step_image_import(context: AcceptanceContext) -> None:
    name = "image-import"
    outcome = context.execute(name, image_import_command(context.image_id))
    if not outcome.clean:
        context.fail(name, "image-local import check cleanup was incomplete")
        return
    context.succeed(name, outcome, reason="image-local import check")


def _step_verification(context: AcceptanceContext) -> None:
    name = "verification"
    if context.runtime_projection is None:
        context.fail(name, "invocation runtime projection is unavailable")
        return
    outcome = context.execute(
        name,
        runtime_verification_command(
            context.root,
            image=context.image_id,
            container=context.container,
            runtime_projection=context.runtime_projection,
        ),
    )
    if not outcome.clean:
        context.fail(name, "runtime verification cleanup was incomplete")
        return
    context.counts(name, outcome, required=False)
    context.succeed(name, outcome)


def _stop_launched_container(context: AcceptanceContext) -> None:
    """Release only the container this invocation created."""

    def failed(reason: str, returncode: int | None = None) -> None:
        record = context.records["launch"]
        record.observations.setdefault("cleanup_failures", []).append(reason)
        if record.status not in ("failed", "interrupted"):
            context.fail("launch", reason, returncode)

    if context.cleanup_started:
        return
    context.cleanup_started = True
    try:
        if context.container:
            outcome = context.execute(
                "launch",
                stop_container_command(context.container),
                log_suffix="-stop",
                timeout=30.0,
            )
            if outcome.returncode != 0 or not outcome.clean or outcome.timed_out:
                failed("invocation container could not be released")
    finally:
        if context.launch_thread is not None:
            # The command's OwnedProcess retains sole child/pipe ownership;
            # joining this worker never signals, reaps or closes borrowed handles.
            context.launch_thread.join(STEP_DEADLINES["launch"] + STEP_GRACE["launch"])
            result = context.launch_outcome
            if (
                context.launch_thread.is_alive()
                or context.launch_error is not None
                or result is None
            ):
                failed("foreground launch coordination did not settle")
                if isinstance(context.launch_error, (KeyboardInterrupt, SystemExit)):
                    raise context.launch_error
            elif result.returncode != 0 or not result.clean or result.timed_out:
                failed(
                    "foreground launch failed or cleanup was incomplete",
                    result.returncode,
                )


def _preflight_payload(items: Sequence[PrerequisiteItem]) -> list[dict[str, object]]:
    return [
        {
            "name": item.name,
            "ok": item.ok,
            "reason": item.reason,
            "observed": item.observed,
            "reviewed": item.reviewed,
        }
        for item in items
    ]


def _summary_text(
    *,
    outcome: str,
    status: int,
    preflight: Sequence[PrerequisiteItem],
    records: dict[str, StepRecord],
    image_id: str,
    source: tuple[tuple[str, int, int], tuple[str, int, int]],
) -> str:
    before, after = source
    lines = [
        "# Jigbox rename host acceptance",
        "",
        f"- outcome: {outcome}",
        f"- runner exit status: {status}",
        f"- image tag: {IMAGE}",
        f"- image id: {image_id or 'unavailable'}",
        f"- source fingerprint before: {before[0]} ({before[1]} files, "
        f"{before[2]} bytes)",
        f"- source fingerprint after: {after[0]} ({after[1]} files, {after[2]} bytes)",
        "",
        "## Explicit acceptance inputs (sanitized placeholders)",
        "",
        "- primary workspace: `<workspace>`",
        "- extra workspace: `<extra-workspace>`",
        "- dedicated Pi home: `<pi-home>`",
        "- evidence bundle directory: `<output-dir>`",
        "",
        "## Preflight prerequisites",
        "",
    ]
    for item in preflight:
        state = "ok" if item.ok else "failed"
        detail = f" - {item.reason}" if item.reason else ""
        lines.append(f"- {item.name}: {state}{detail}")
    lines += [
        "",
        "## Acceptance checks",
        "",
        "Executed in dependency order; `scripts/check-green` runs bare, with no",
        "forwarded runner arguments and no narrowed scope, before any narrowed",
        "check or image build.",
        "",
    ]
    for name in STEP_ORDER:
        record = records[name]
        counts = ", ".join(
            f"{key}={value}" for key, value in sorted(record.counts.items())
        )
        detail = record.reason or counts
        lines.append(
            f"- {name}: {record.status}"
            f"{f' (status {record.returncode})' if record.returncode not in (None,) else ''}"
            f"{f' - {detail}' if detail else ''}"
        )
    lines += [
        "",
        "## Reading the bundle",
        "",
        "- `results.json` is the machine-readable observation set; each step keeps",
        "  its recorded status, return code, counts and observations.",
        "- `logs/<step>.log` holds the complete captured stdout/stderr for every",
        "  executed step, with the command identity and final status footer.",
        "- A `not-run` step means a prerequisite or dependency did not succeed; it",
        "  is never a pass. Incomplete process cleanup is recorded as a failure.",
        "- No reviewed or local configuration bytes, cache content, or host",
        "  environment values are published here.",
        "",
    ]
    return "\n".join(lines)


def run_acceptance(
    options: Options,
    *,
    run: Callable[..., CommandOutcome] = run_command,
    repository_root: Path | None = None,
    environ: dict[str, str] | None = None,
    confinement: Callable[[Path], ConfinementProof | None] = prove_confinement,
    fingerprint: Callable[[Path], tuple[str, int, int]] = compute_source_fingerprint,
) -> int:
    """Execute the whole acceptance sequence and write the private bundle."""
    root = Path(repository_root) if repository_root is not None else REPO_ROOT
    problems = input_problems(options)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 2
    make_output_directory(options.output_dir)
    logs = options.output_dir / "logs"
    logs.mkdir(mode=BUNDLE_DIRECTORY_MODE)
    environment = dict(environ if environ is not None else os.environ)
    environment["HOME"] = str(options.pi_home.parent)
    records = {name: StepRecord(name) for name in STEP_ORDER}

    preflight = run_preflight(
        repository_root=root, run=run, environ=environment, confinement=confinement
    )
    proof = preflight.proof
    for record in records.values():
        record.status = "not-run"
        record.reason = "preflight prerequisite failed"

    outcome = "preflight-failed"
    status = 3
    image_id = ""
    before = ("unavailable", 0, 0)
    after = ("unavailable", 0, 0)
    if preflight.ok and proof is not None:
        context = AcceptanceContext(
            options=options,
            run=run,
            root=root,
            environment=environment,
            records=records,
            logs=logs,
        )
        before = fingerprint(root)
        interrupted: BaseException | None = None
        for name in STEP_ORDER:
            blocked = [
                predecessor
                for predecessor in STEP_PREREQUISITES[name]
                if records[predecessor].status != "ok"
            ]
            if blocked:
                records[name].status = "not-run"
                records[name].reason = f"blocked by: {', '.join(blocked)}"
                continue
            records[name].status = "running"
            records[name].reason = ""
            if name == "build":
                fresh = confinement(root)
                if proof_identity(fresh) != proof_identity(proof):
                    records[name].status = "not-run"
                    records[name].reason = (
                        "the effective context or ignore selection changed after "
                        "preflight; a fresh valid confinement assertion is required"
                    )
                    continue
            try:
                if name == "check-green":
                    _step_check_green(context)
                elif name == "dockerfile":
                    _step_dockerfile(context)
                elif name == "configuration":
                    _step_configuration(context)
                elif name == "build":
                    _step_build(context)
                elif name == "launch":
                    _step_launch(context, proof)
                elif name == "mounts":
                    _step_mounts(context)
                elif name == "image-import":
                    _step_image_import(context)
                else:
                    _step_verification(context)
            except BaseException as error:  # a step crash is never a success
                if isinstance(error, (KeyboardInterrupt, SystemExit)):
                    interrupted = error
                    records[name].status = "interrupted"
                    records[name].reason = f"{type(error).__name__}"
                    for remaining in STEP_ORDER:
                        if records[remaining].status == "not-run":
                            records[remaining].reason = "interrupted by an earlier step"
                    break
                records[name].status = "failed"
                records[name].reason = f"{type(error).__name__}: {error}"
        try:
            _stop_launched_container(context)
        except BaseException as error:
            cleanup_reason = f"invocation cleanup failed: {type(error).__name__}"
            record = records["launch"]
            record.observations.setdefault("cleanup_failures", []).append(
                cleanup_reason
            )
            if record.status not in ("failed", "interrupted"):
                context.fail("launch", cleanup_reason)
            if (
                isinstance(error, (KeyboardInterrupt, SystemExit))
                and interrupted is None
            ):
                interrupted = error
        after = fingerprint(root)
        image_id = context.image_id
        if interrupted is not None:
            outcome, status = "interrupted", 130
        elif after != before:
            outcome, status = "source-drift", 4
        else:
            failures = [
                records[name] for name in STEP_ORDER if records[name].status != "ok"
            ]
            if failures:
                outcome = "incomplete"
                status = next(
                    (r.returncode for r in failures if r.returncode not in (None, 0)),
                    1,
                )
            else:
                outcome, status = "success", 0

    payload = {
        "outcome": outcome,
        "status": status,
        "image": {"tag": IMAGE, "id": image_id},
        "source": {
            "before": {"digest": before[0], "files": before[1], "bytes": before[2]},
            "after": {"digest": after[0], "files": after[1], "bytes": after[2]},
        },
        "inputs": {
            "workspace": "<workspace>",
            "extra_workspace": "<extra-workspace>",
            "pi_home": "<pi-home>",
            "output_dir": "<output-dir>",
        },
        "preflight": _preflight_payload(preflight.items),
        "steps": {name: records[name].as_dict() for name in STEP_ORDER},
    }
    write_bytes(
        options.output_dir / "results.json",
        (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    write_bytes(
        options.output_dir / "summary.md",
        _summary_text(
            outcome=outcome,
            status=status,
            preflight=preflight.items,
            records=records,
            image_id=image_id,
            source=(before, after),
        ).encode("utf-8"),
    )
    return status


def main(argv: Sequence[str] | None = None) -> int:
    try:
        options = parse_options(sys.argv[1:] if argv is None else list(argv))
    except AcceptanceArgumentError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return run_acceptance(options)


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
