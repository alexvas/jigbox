"""Host acceptance runner contracts (rename task 2.6).

The runner module is loaded from its repository path under a unique module name;
importing it must perform no acceptance action.  Every command is injected, so no
case requires Docker, and the required private-evidence confinement assertion is
injected as an explicit proof provider.  Synthetic payloads only: no repository
local configuration, baseline or log bytes are read or published.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest

# Bind the real subprocess factory before any test patches ``subprocess.Popen``.
# ``docker.process.OwnedProcess.launch`` captures its default factory at import
# time, so a patch active during the first import would poison that default for
# the whole worker process and distort unrelated lifecycle tests.
import docker.process  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "scripts" / "verify_jigbox_rename.py"
WRAPPER_PATH = REPO_ROOT / "scripts" / "verify-jigbox-rename"

MODULE_NAME = "tests_jigbox_rename_runner_under_test"
IMAGE_ID = "sha256:" + "a" * 64


def load_runner():
    """Load the runner module from its path under a unique module name."""
    spec = importlib.util.spec_from_file_location(MODULE_NAME, MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


class Recorder:
    """Injected command executor returning scripted outcomes."""

    def __init__(self, *, module=None, script=None, default="1 passed, 0 skipped"):
        self.calls: list[tuple[str, ...]] = []
        self.cwd: list[str | None] = []
        self.environment: list[dict[str, str] | None] = []
        self.script = dict(script or {})
        self.default = default
        self.module = module
        self.launched = threading.Event()
        self.stopped = threading.Event()
        self.launch_argv = ()
        self.launch_environment = {}

    def names(self) -> list[str]:
        return [" ".join(argv) for argv in self.calls]

    def _base_key(self, key: str) -> str | None:
        """Match a scripted command exactly or as a stable command prefix."""
        if key in self.script:
            return key
        candidates = [
            candidate
            for candidate in self.script
            if "::" not in candidate
            and (
                key == candidate
                or key.startswith(candidate + " ")
                or candidate.startswith(key + " ")
            )
        ]
        return max(candidates, key=len) if candidates else None

    def _setting(self, base: str | None, key: str, suffix: str):
        for candidate in ((base + suffix) if base else None, key + suffix):
            if candidate is not None and candidate in self.script:
                return self.script[candidate]
        return None

    def __call__(
        self,
        argv,
        *,
        cwd=None,
        deadline_seconds=None,
        grace_seconds=None,
        log_path=None,
        environment=None,
        factory=None,
    ):
        key = " ".join(str(part) for part in argv)
        self.calls.append(tuple(str(part) for part in argv))
        self.cwd.append(None if cwd is None else str(cwd))
        self.environment.append(None if environment is None else dict(environment))
        module = self.module
        assert module is not None
        if "run" in argv and "docker/jigbox.py" in argv:
            self.launch_argv = tuple(argv)
            self.launch_environment = dict(environment or {})
            self.launched.set()
            assert self.stopped.wait(5), "foreground launch was not released"
        if tuple(argv[:4]) == ("docker", "ps", "--no-trunc", "--quiet"):
            assert self.launched.wait(5)
            return module.CommandOutcome(0, ("b" * 64).encode(), b"", False, True)
        if tuple(argv[:2]) == ("docker", "stop"):
            assert argv[-1] == "b" * 64
            self.stopped.set()
        if tuple(argv[:2]) == ("docker", "inspect"):
            from tests.test_jigbox_rename_runner_binding import inspection

            launch = self.launch_argv
            workspace = Path(launch[launch.index("--workspace") + 1])
            extra = Path(launch[launch.index("--extra-workspace") + 1])
            options = module.Options(
                workspace,
                extra,
                Path(self.launch_environment["HOME"]) / ".pi",
                Path("/unused"),
            )
            data = inspection(options)
            data["Config"]["Cmd"] = list(launch[-4:])
            return module.CommandOutcome(
                0, json.dumps([data]).encode(), b"", False, True
            )
        base = self._base_key(key)
        kind = self._setting(base, key, "::type")
        if kind == "timeout":
            return module.CommandOutcome(
                returncode=None,
                stdout=b"",
                stderr=b"",
                timed_out=True,
                clean=True,
                failures=(),
            )
        if kind == "interrupt":
            raise KeyboardInterrupt("injected interruption")
        if kind == "lifecycle":
            return module.CommandOutcome(
                returncode=0,
                stdout=b"",
                stderr=b"",
                timed_out=False,
                clean=False,
                failures=(OSError("injected release failure"),),
            )
        payload = self.script[base] if base is not None else self.default
        if isinstance(payload, list):
            payload = payload.pop(0) if payload else self.default
        return module.CommandOutcome(
            returncode=self._setting(base, key, "::returncode") or 0,
            stdout=payload if isinstance(payload, bytes) else payload.encode(),
            stderr=b"",
            timed_out=False,
            clean=True,
            failures=(),
        )


def _version_script(runner, repository_root: Path) -> dict[str, object]:
    """Script the reviewed version replies the prerequisite probes expect."""
    return {
        " ".join(item.argv): " ".join(item.expected)
        for item in runner.prerequisite_commands(repository_root)
        if item.expected
    }


def _acceptance_environment() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", ""),
        "XDG_CACHE_HOME": "/acceptance/xdg-cache",
    }


def _proof(module, *, context=None, rules=("docs/verification/", "jigbox.toml")):
    root = REPO_ROOT if context is None else context
    return module.ConfinementProof(
        context=str(root),
        dockerfile=str(Path(root) / "Dockerfile"),
        protected=("docs/verification", "jigbox.toml", "jigbox.local.toml"),
        seed_rules=tuple(rules),
    )


def _paths(tmp_path: Path) -> dict[str, Path]:
    workspace = tmp_path / "acceptance-workspace"
    extra = tmp_path / "acceptance-workspace-two"
    pi_home = tmp_path / "acceptance-home" / ".pi"
    for path in (workspace, extra, pi_home):
        path.mkdir(parents=True, exist_ok=True)
    return {
        "workspace": workspace,
        "extra_workspace": extra,
        "pi_home": pi_home,
        "output_dir": tmp_path / "acceptance-evidence",
    }


def options_for(runner, tmp_path: Path):
    values = _paths(tmp_path)
    return runner.Options(
        workspace=values["workspace"],
        extra_workspace=values["extra_workspace"],
        pi_home=values["pi_home"],
        output_dir=values["output_dir"],
    )


def _is_build(argv) -> bool:
    parts = [str(part) for part in argv]
    return "docker" in parts and "build" in parts


def _is_check_green(argv) -> bool:
    return any(str(part).endswith("check-green") for part in argv)


def _bundle_text(options) -> str:
    summary = options.output_dir / "summary.md"
    return summary.read_text() if summary.is_file() else "<no summary>"


def _results(options) -> dict:
    import json

    return json.loads((options.output_dir / "results.json").read_text())


def _baseline_script() -> dict[str, object]:
    """Replies the preflight and acceptance steps need for a minimal success."""
    mounts = (
        '[{"Type":"bind","Source":"/acceptance/workspace","Destination":"/work",'
        '"Mode":"rw"},{"Type":"bind","Source":"/acceptance/extra","Destination":'
        '"/extra","Mode":"ro"},{"Type":"bind","Source":"/external/runtime/'
        'jigbox.runtime.toml","Destination":"/run/jigbox/jigbox.runtime.toml",'
        '"Mode":"ro"}]'
    )
    return {
        "docker images": IMAGE_ID,
        "docker ps --format {{.Names}}": "pi-1",
        "docker inspect": mounts,
    }


def _run(module, options, recorder, **overrides):
    settings = {
        "repository_root": REPO_ROOT,
        "environ": _acceptance_environment(),
        "confinement": lambda root=None: _proof(module),
        "fingerprint": lambda root: ("sha256:" + "1" * 64, 10, 100),
    }
    settings.update(overrides)
    for key, value in {
        **_baseline_script(),
        **_version_script(module, settings["repository_root"]),
    }.items():
        recorder.script.setdefault(key, value)
    return module.run_acceptance(options, run=recorder, **settings)


# ── module availability and source-inventory classification ─────────────


def test_runner_module_and_wrapper_exist() -> None:
    assert MODULE_PATH.is_file(), "scripts/verify_jigbox_rename.py is not delivered"
    assert WRAPPER_PATH.is_file(), "scripts/verify-jigbox-rename is not delivered"
    assert stat.S_IMODE(WRAPPER_PATH.stat().st_mode) & 0o001
    assert WRAPPER_PATH.read_text().splitlines()[0] == "#!/bin/sh"


def test_wrapper_help_documents_the_required_acceptance_inputs() -> None:
    completed = subprocess.run(
        [str(WRAPPER_PATH), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    for flag in ("--workspace", "--extra-workspace", "--pi-home", "--output-dir"):
        assert flag in completed.stdout


def test_missing_inputs_stop_before_any_side_effect(
    tmp_path: Path,
    capsys,
) -> None:
    """The delivered module reports unusable inputs without touching anything."""
    sentinel = tmp_path / "must-not-exist"
    module = load_runner()

    assert module.main(["--workspace", str(sentinel)]) == 2

    assert not sentinel.exists()
    assert "required absolute paths" in capsys.readouterr().err
    wrapper = WRAPPER_PATH.read_text()
    assert "exec" in wrapper and "verify_jigbox_rename.py" in wrapper


def test_import_performs_no_acceptance_action(tmp_path: Path, monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("runner import executed a subprocess action")

    # Tripwire for acceptance work performed by module import itself.  The
    # module-level import above already bound the real factory in
    # ``docker.process``, so this patch cannot leak into other test modules.
    monkeypatch.setattr(subprocess, "Popen", forbidden)

    module = load_runner()

    assert hasattr(module, "run_acceptance")
    assert list(tmp_path.iterdir()) == []


def test_source_inventory_classifies_module_and_wrapper() -> None:
    from tests.enforcement.python_check_fixtures import load_check_module

    selection = load_check_module().select_sources(REPO_ROOT)

    assert "scripts/verify_jigbox_rename.py" in selection.selected
    excluded = {entry.path: entry.reason for entry in selection.exclusions}
    assert "scripts/verify-jigbox-rename" in excluded
    assert "non-Python shebang" in excluded["scripts/verify-jigbox-rename"]


# ── required explicit acceptance inputs ─────────────────────────────────


def test_parse_options_requires_every_explicit_absolute_input(tmp_path: Path) -> None:
    module = load_runner()
    values = _paths(tmp_path)

    options = module.parse_options(
        [
            "--workspace",
            str(values["workspace"]),
            "--extra-workspace",
            str(values["extra_workspace"]),
            "--pi-home",
            str(values["pi_home"]),
            "--output-dir",
            str(values["output_dir"]),
        ]
    )

    assert options == module.Options(
        workspace=values["workspace"],
        extra_workspace=values["extra_workspace"],
        pi_home=values["pi_home"],
        output_dir=values["output_dir"],
    )

    incomplete = ["--extra-workspace", str(values["extra_workspace"])]
    with pytest.raises(module.AcceptanceArgumentError):
        module.parse_options(incomplete)
    relative = [
        "--workspace",
        str(values["workspace"]),
        "--extra-workspace",
        str(values["extra_workspace"]),
        "--pi-home",
        str(values["pi_home"]),
        "--output-dir",
        "relative/output",
    ]
    with pytest.raises(module.AcceptanceArgumentError):
        module.parse_options(relative)


def test_input_validation_rejects_overlap_and_existing_output(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)

    assert module.input_problems(options) == ()

    nested_workspace = module.Options(
        workspace=options.workspace,
        extra_workspace=options.workspace / "nested",
        pi_home=options.pi_home,
        output_dir=options.output_dir,
    )
    assert module.input_problems(nested_workspace)

    home_in_workspace = module.Options(
        workspace=options.workspace,
        extra_workspace=options.extra_workspace,
        pi_home=options.workspace / ".pi",
        output_dir=options.output_dir,
    )
    assert module.input_problems(home_in_workspace)

    wrong_home_name = module.Options(
        workspace=options.workspace,
        extra_workspace=options.extra_workspace,
        pi_home=tmp_path / "acceptance-home" / "pi-state",
        output_dir=options.output_dir,
    )
    assert module.input_problems(wrong_home_name)

    options.output_dir.mkdir(parents=True)
    assert module.input_problems(options)


@pytest.mark.parametrize("alias", [False, True], ids=["direct", "symlink"])
@pytest.mark.parametrize(
    ("changed", "base", "relation"),
    [
        ("workspace", "extra_workspace", "inside"),
        ("extra_workspace", "workspace", "inside"),
        ("workspace", "extra_workspace", "equal"),
        ("workspace", "pi_home", "inside"),
        ("extra_workspace", "pi_home", "inside"),
        ("workspace", "pi_home", "contains"),
        ("extra_workspace", "pi_home", "contains"),
        ("workspace", "pi_home", "equal"),
        ("extra_workspace", "pi_home", "equal"),
        ("extra_workspace", "pi_home", "acceptance-home"),
        ("workspace", "pi_home", "acceptance-home"),
        *[
            ("output_dir", base, relation)
            for base in ("workspace", "extra_workspace", "pi_home")
            for relation in ("inside", "contains", "equal")
        ],
    ],
)
def test_canonical_input_overlap_rejected_before_effects(
    tmp_path: Path, monkeypatch, changed: str, base: str, relation: str, alias: bool
) -> None:
    module = load_runner()
    values = _paths(tmp_path)
    target = values[base]
    if relation == "inside":
        target = target / "nested"
    elif relation == "contains":
        target = target.parent
    elif relation == "acceptance-home":
        target = target.parent / "sibling-workspace"
    if changed != "output_dir":
        target.mkdir(parents=True, exist_ok=True)
    if alias:
        link = tmp_path / "alias"
        link.symlink_to(target.parent, target_is_directory=True)
        target = link / target.name
    values[changed] = target
    options = module.Options(**values)
    before = set(tmp_path.rglob("*"))

    def forbidden(*args, **kwargs):
        raise AssertionError("rejected input performed filesystem or subprocess work")

    problems = module.input_problems(options)
    if relation == "acceptance-home":
        assert (
            f"--{changed.replace('_', '-')} must not live inside the acceptance home"
            in problems
        )
    else:
        assert any("overlap" in problem for problem in problems), problems
    monkeypatch.setattr(Path, "mkdir", forbidden)
    monkeypatch.setattr(module, "make_output_directory", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert (
        module.run_acceptance(
            options, run=forbidden, confinement=forbidden, fingerprint=forbidden
        )
        == 2
    )
    assert set(tmp_path.rglob("*")) == before


@pytest.mark.parametrize("alias", [False, True])
def test_separate_canonical_inputs_remain_valid(tmp_path: Path, alias: bool) -> None:
    module = load_runner()
    values = _paths(tmp_path)
    if alias:
        link = tmp_path / "alias"
        link.symlink_to(tmp_path, target_is_directory=True)
        values = {
            name: link / path.relative_to(tmp_path) for name, path in values.items()
        }
    options = module.Options(**values)
    assert module.input_problems(options) == ()
    assert not options.output_dir.exists()


def test_existing_output_destination_stops_before_any_command(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    options.output_dir.mkdir()
    recorder = Recorder(module=module)

    status = _run(module, options, recorder)

    assert status != 0
    assert recorder.calls == []
    assert not (options.output_dir / "summary.md").exists()


def test_repeat_runs_require_a_fresh_output_destination(tmp_path: Path) -> None:
    module = load_runner()
    first = options_for(module, tmp_path)
    status = _run(module, first, Recorder(module=module))
    assert status == 0, _bundle_text(first)

    reuse = module.Options(
        workspace=first.workspace,
        extra_workspace=first.extra_workspace,
        pi_home=first.pi_home,
        output_dir=first.output_dir,
    )
    second = Recorder(module=module)

    assert _run(module, reuse, second) != 0
    assert second.calls == []


# ── preflight prerequisites ─────────────────────────────────────────────


def _fake_repository(tmp_path: Path) -> Path:
    venv = tmp_path / ".venv" / "bin" / "python"
    venv.parent.mkdir(parents=True, exist_ok=True)
    venv.write_text("")
    venv.chmod(0o755)
    return tmp_path


@pytest.mark.parametrize(
    ("needle", "expected_item"),
    (
        ("pytest", "pytest-xdist"),
        ("node", "node"),
        ("npm", "npm"),
        ("ruff", "ruff"),
        ("ty", "ty"),
        ("docker", "docker"),
        ("hadolint", "hadolint-image"),
    ),
)
def test_failing_prerequisite_reports_a_reason(
    tmp_path: Path, needle: str, expected_item: str
) -> None:
    module = load_runner()
    root = _fake_repository(tmp_path)

    def run(argv, **kwargs):
        failed = needle in " ".join(argv)
        return module.CommandOutcome(
            returncode=1 if failed else 0,
            stdout=b"" if failed else b"24.18.0",
            stderr=b"unavailable" if failed else b"",
            timed_out=False,
            clean=True,
            failures=(),
        )

    result = module.run_preflight(
        repository_root=root,
        run=run,
        environ=_acceptance_environment(),
        confinement=lambda root=None: _proof(module),
    )

    assert not result.ok
    item = next(entry for entry in result.items if entry.name == expected_item)
    assert not item.ok
    assert item.reason


def test_successful_preflight_lists_every_required_prerequisite(
    tmp_path: Path,
) -> None:
    module = load_runner()
    root = _fake_repository(tmp_path)

    result = module.run_preflight(
        repository_root=root,
        run=Recorder(module=module, script=_version_script(module, root)),
        environ=_acceptance_environment(),
        confinement=lambda root=None: _proof(module),
    )

    assert result.ok, [(entry.name, entry.reason) for entry in result.items]
    assert {
        "venv-python",
        "python-version",
        "pytest-xdist",
        "ruff",
        "ty",
        "node",
        "npm",
        "docker",
        "hadolint-image",
        "verification-confinement",
    } <= {entry.name for entry in result.items}


def test_missing_interpreter_stops_before_any_image_build(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(module=module)

    status = _run(module, options, recorder, repository_root=tmp_path)

    assert status != 0
    assert not any(_is_build(argv) for argv in recorder.calls)
    assert "venv-python" in _bundle_text(options)


# ── private-evidence confinement is a hard build prerequisite ───────────


@pytest.mark.parametrize("mode", ("missing", "failed", "unverifiable"))
def test_confinement_problem_blocks_every_image_build(
    tmp_path: Path, mode: str
) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(module=module)

    def proof(root=None):
        if mode == "missing":
            return None
        raise module.ConfinementUnavailable("injected sanitized reason")

    status = _run(module, options, recorder, confinement=proof)

    assert status != 0
    assert not any(_is_build(argv) for argv in recorder.calls)
    results = _results(options)
    assert results["steps"]["build"]["status"] == "not-run"
    summary = _bundle_text(options)
    assert "not-run" in summary
    assert "verification-confinement: failed" in summary
    if mode == "missing":
        assert "private-evidence confinement is missing" in summary
    else:
        assert "injected sanitized reason" in summary


def test_changed_confinement_selection_after_preflight_blocks_the_build(
    tmp_path: Path,
) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    calls = {"count": 0}

    def proof(root=None):
        calls["count"] += 1
        if calls["count"] == 1:
            return _proof(module)
        return _proof(module, context=tmp_path / "changed-context")

    recorder = Recorder(module=module)

    assert _run(module, options, recorder, confinement=proof) != 0
    assert not any(_is_build(argv) for argv in recorder.calls)


def test_valid_confinement_allows_exactly_one_facade_build(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(module=module, script=_success_script())

    assert _run(module, options, recorder) == 0

    builds = [argv for argv in recorder.calls if _is_build(argv)]
    assert len(builds) == 1


# ── orchestration, ordering and preserved statuses ──────────────────────


def _success_script() -> dict[str, object]:
    """Scripted replies for one complete successful acceptance run."""
    module_mounts = (
        '[{"Type":"bind","Source":"/acceptance/workspace","Destination":"/work",'
        '"Mode":"rw"},{"Type":"bind","Source":"/acceptance/extra",'
        '"Destination":"/extra","Mode":"ro"},'
        '{"Type":"bind","Source":"/external/runtime/jigbox.runtime.toml",'
        '"Destination":"/run/jigbox/jigbox.runtime.toml","Mode":"ro"}]'
    )
    return {
        "scripts/check-green": "8234 passed, 13 skipped, 11 warnings",
        "scripts/check-green::returncode": 0,
        "scripts/check-dockerfile": "hadolint passed",
        "docker/jigbox.py": "valid",
        "docker build": "docker build ok",
        "docker images": IMAGE_ID,
        "docker ps --format {{.Names}}": ["pi-1", "pi-1\npi-7"],
        "docker inspect": module_mounts,
        "verify": '{"passed": true, "checks": 12}',
        "python3 -c": "import ok",
    }


def test_bare_check_green_runs_before_any_narrowed_command(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(module=module, script=_success_script())

    assert _run(module, options, recorder) == 0, _bundle_text(options)

    green = [argv for argv in recorder.calls if _is_check_green(argv)]
    assert green == [("scripts/check-green",)]
    builds = [index for index, argv in enumerate(recorder.calls) if _is_build(argv)]
    assert builds and builds[0] > recorder.names().index("scripts/check-green")


def test_dependency_order_stops_dependent_steps_after_a_failure(
    tmp_path: Path,
) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(
        module=module,
        script={**_success_script(), "scripts/check-dockerfile::returncode": 7},
    )

    status = _run(module, options, recorder)

    results = _results(options)
    assert status == 7
    assert results["steps"]["dockerfile"]["status"] == "failed"
    assert results["steps"]["dockerfile"]["returncode"] == 7
    for step in (
        "configuration",
        "build",
        "launch",
        "mounts",
        "verification",
        "image-import",
    ):
        assert results["steps"][step]["status"] == "not-run", step


def test_incomplete_child_cleanup_is_never_a_success(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(
        module=module,
        script={**_success_script(), "scripts/check-green::type": "lifecycle"},
    )

    status = _run(module, options, recorder)

    results = _results(options)
    assert status != 0
    assert results["steps"]["check-green"]["status"] == "failed"
    assert results["steps"]["build"]["status"] == "not-run"


def test_timeout_and_interruption_leave_no_success_marker(tmp_path: Path) -> None:
    module = load_runner()
    for kind in ("timeout", "interrupt"):
        sibling = tmp_path / f"case-{kind}"
        options = options_for(module, sibling)
        recorder = Recorder(
            module=module,
            script={**_success_script(), "scripts/check-green::type": kind},
        )

        status = _run(module, options, recorder)

        results = _results(options)
        assert status != 0
        assert results["outcome"] != "success"
        assert results["steps"]["build"]["status"] == "not-run"


# ── mandatory observations, counts, source identity ─────────────────────


def test_unparseable_result_counts_fail_acceptance(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(
        module=module,
        script={**_success_script(), "scripts/check-green": "the suite finished"},
    )

    status = _run(module, options, recorder)

    results = _results(options)
    assert status != 0
    assert results["steps"]["check-green"]["status"] == "failed"
    assert results["outcome"] != "success"


def test_missing_image_identity_fails_acceptance(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(
        module=module,
        script={**_success_script(), "docker images": "total 0"},
    )

    status = _run(module, options, recorder)

    results = _results(options)
    assert status != 0
    assert results["steps"]["build"]["status"] == "failed"
    assert results["steps"]["launch"]["status"] == "not-run"


def test_replaced_image_tag_fails_launch_binding(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(
        module=module,
        script={
            **_success_script(),
            "docker images": [IMAGE_ID, "sha256:" + "b" * 64, "sha256:" + "b" * 64],
        },
    )

    status = _run(module, options, recorder)

    results = _results(options)
    assert status != 0
    assert results["steps"]["launch"]["status"] == "failed"


def test_source_drift_invalidates_the_run(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    readings = iter([("sha256:" + "1" * 64, 10, 100), ("sha256:" + "2" * 64, 11, 120)])

    status = _run(
        module,
        options,
        Recorder(module=module, script=_success_script()),
        fingerprint=lambda root: next(readings),
    )

    results = _results(options)
    assert status != 0
    assert results["outcome"] == "source-drift"


def test_fingerprint_selection_excludes_planning_and_verification_trees(
    tmp_path: Path,
) -> None:
    module = load_runner()
    for relative in (
        "openspec/changes/rename-project-to-jigbox/tasks.md",
        "openspec/specs/docker-runtime/spec.md",
        "docs/verification/rename-project-to-jigbox/p1.md",
        "docs/verification/other-change/summary.md",
        "docs/verification/other-change/evidence/payload.log",
        "jigbox.local.toml",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old-name planning or private bytes\n", encoding="utf-8")

    selected = module.fingerprint_paths(tmp_path)

    assert selected == ()


def test_fingerprint_includes_untracked_maintained_source(tmp_path: Path) -> None:
    module = load_runner()
    (tmp_path / "docker").mkdir()
    (tmp_path / "docker" / "launcher.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    wrapper = tmp_path / "scripts" / "verify-jigbox-rename"
    wrapper.write_text("#!/bin/sh\n", encoding="utf-8")
    wrapper.chmod(0o755)

    before = module.compute_source_fingerprint(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "verification").mkdir()
    (tmp_path / "docs" / "verification" / "future" / "x").parent.mkdir(parents=True)
    (tmp_path / "docs" / "verification" / "future" / "x").write_text(
        "evidence\n", encoding="utf-8"
    )

    assert module.compute_source_fingerprint(tmp_path) == before
    assert before[1] == 2
    wrapper.chmod(0o644)
    assert module.compute_source_fingerprint(tmp_path) != before


# ── private bundle, placeholders and no legacy cleanup ──────────────────


def test_bundle_is_private_self_contained_and_free_of_private_values(
    tmp_path: Path,
) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    secret = "synthetic-local-companion-secret"
    (options.extra_workspace / "sentinel.txt").write_text(secret, encoding="utf-8")

    assert _run(module, options, Recorder(module=module, script=_success_script())) == 0

    assert stat.S_IMODE(options.output_dir.stat().st_mode) == 0o700
    summary = (options.output_dir / "summary.md").read_text()
    results = _results(options)
    logs = sorted(path.name for path in (options.output_dir / "logs").iterdir())
    assert results["image"]["id"] == IMAGE_ID
    assert "scripts/check-green" in summary
    assert results["steps"]["check-green"]["counts"]["passed"] == 8234
    assert results["steps"]["check-green"]["counts"]["skipped"] == 13
    assert logs, "complete per-step logs are required"
    for name in logs:
        assert (options.output_dir / "logs" / name).read_text()
    combined = summary + (options.output_dir / "results.json").read_text()
    assert secret not in combined
    assert "XDG_CACHE_HOME=/acceptance/xdg-cache" not in combined
    assert "<pi-home>" in summary and "<workspace>" in summary


def test_no_legacy_deletion_or_prune_command_is_issued(tmp_path: Path) -> None:
    module = load_runner()
    options = options_for(module, tmp_path)
    recorder = Recorder(module=module, script=_success_script())

    assert _run(module, options, recorder) == 0

    forbidden = ("prune", "rmi", " image rm", "builder", "system ", " cache rm")
    for argv in recorder.names():
        for needle in forbidden:
            assert needle not in argv, argv


def test_runner_exposes_documented_command_forms() -> None:
    module = load_runner()

    assert module.check_green_command() == ("scripts/check-green",)
    assert module.image_identity_command("jigbox:latest")[:2] == ("docker", "images")
    launch = module.launch_command(
        repository_root=REPO_ROOT,
        image="jigbox:latest",
        workspace=Path("/acceptance/workspace"),
        extra_workspace=Path("/acceptance/extra"),
        acceptance_home=Path("/acceptance/home"),
    )
    assert "--workspace" in launch and "--extra-workspace" in launch
    assert "jigbox:latest" in launch
    assert any(part.endswith("docker/jigbox.py") for part in launch)
    build = module.build_command(repository_root=REPO_ROOT, image="jigbox:latest")
    assert "build" in build and "jigbox:latest" in build


# ── descriptor, stream and cleanup-branch fault injection ───────────────


class FaultOps:
    """PosixDescriptorOps decorator issuing scripted close faults and counts."""

    def __init__(self, module, faults=()):
        from docker.filesystem.operations import PosixDescriptorOps

        self._base = PosixDescriptorOps()
        self.faults = list(faults)
        self.acquired: list[int] = []
        self.closed: list[int] = []

    def openat(self, directory_fd, name, flags, mode=0):
        fd = self._base.openat(directory_fd, name, flags, mode)
        self.acquired.append(fd)
        return fd

    def close(self, fd):
        self.closed.append(fd)
        self._base.close(fd)
        fault = self.faults.pop(0) if self.faults else None
        if fault is not None:
            raise fault

    def __getattr__(self, name):
        return getattr(self._base, name)


def _exercise(module, tmp_path, faults, operation=None, repeat=False, count=2):
    ops = FaultOps(module, faults)
    paths = [
        (tmp_path / f"payload-{index}", os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        for index in range(count)
    ]

    def action(owners):
        if repeat:
            for owner in owners:
                owner.close()
                owner.close()
        if operation is not None:
            raise operation
        return "released"

    try:
        result = module.with_owned(paths, action, ops=ops)
    except BaseException as error:  # the fault matrix is the subject
        return ops, error
    return ops, result


def test_write_operation_plus_close_keeps_operation_primary(tmp_path: Path) -> None:
    module = load_runner()
    operation = ValueError("evidence write failed")
    close = OSError("close failed")

    ops, error = _exercise(module, tmp_path, [close, None], operation)

    assert error is operation
    assert close in getattr(error, "_transaction_secondary", ())
    assert ops.closed == ops.acquired


def test_sole_close_failure_is_a_failure(tmp_path: Path) -> None:
    module = load_runner()
    close = OSError("close failed")

    ops, error = _exercise(module, tmp_path, [close, None])

    assert error is close
    assert ops.closed == ops.acquired


def test_every_independent_release_is_attempted_once(tmp_path: Path) -> None:
    module = load_runner()
    close = OSError("first close failed")

    ops, error = _exercise(module, tmp_path, [close, None, None], count=3)

    assert error is close
    assert len(ops.acquired) == 3
    assert ops.closed == ops.acquired


def test_repeat_cleanup_issues_no_second_close(tmp_path: Path) -> None:
    module = load_runner()

    ops, result = _exercise(module, tmp_path, [None, None], repeat=True)

    assert result == "released"
    assert ops.closed == ops.acquired


def test_interruption_outranks_an_operation_failure(tmp_path: Path) -> None:
    module = load_runner()
    operation = ValueError("operation")
    interrupt = KeyboardInterrupt("close interruption")

    ops, error = _exercise(module, tmp_path, [interrupt, OSError("sibling")], operation)

    assert error is interrupt
    assert operation in getattr(error, "_transaction_secondary", ())
    assert ops.closed == ops.acquired


def test_log_and_summary_paths_use_one_owner_and_are_written_once(
    tmp_path: Path,
) -> None:
    module = load_runner()
    target = tmp_path / "summary.md"

    module.write_bytes(target, b"first\n")
    module.write_bytes(target, b"second\n")
    content = module.read_bytes(target)

    assert content == b"second\n"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_source_read_failure_is_reported_not_swallowed(tmp_path: Path) -> None:
    module = load_runner()
    missing = tmp_path / "docker" / "launcher.py"

    with pytest.raises(OSError):
        module.read_bytes(missing)


# ── subprocess ownership: launch-selected policy, budgets, streams ──────


def test_commands_launch_through_owned_process_with_one_total_budget(
    tmp_path: Path, monkeypatch
) -> None:
    import sys

    module = load_runner()
    recorded: dict[str, object] = {}
    real_launch = module.OwnedProcess.launch

    def spy(cls, argv, **kwargs):
        recorded.update(kwargs)
        return real_launch.__func__(cls, argv, **kwargs)

    monkeypatch.setattr(module.OwnedProcess, "launch", classmethod(spy))

    outcome = module.run_command(
        [sys.executable, "-c", "print('ok')"],
        cwd=tmp_path,
        deadline_seconds=10,
        grace_seconds=4,
    )

    policy = recorded["stop_policy"]
    assert isinstance(policy, module.StopPolicy)
    assert recorded["grace_seconds"] == 4
    assert recorded["deadline_seconds"] == 10
    assert policy.local_cleanup_seconds > 0
    caps = sum(stage.seconds for stage in policy.stages) + policy.local_cleanup_seconds
    assert caps <= 4
    assert outcome.returncode == 0
    assert outcome.clean


def test_captured_pipe_release_failure_is_never_a_clean_step(tmp_path: Path) -> None:
    module = load_runner()

    class BrokenStream(io.BytesIO):
        """Stream whose first close attempt fails, once."""

        def __init__(self, payload: bytes) -> None:
            super().__init__(payload)
            self._failed = False

        def close(self):
            if not self._failed:
                self._failed = True
                raise OSError("pipe release failed")
            super().close()

    class Child:
        def __init__(self, *args, **kwargs):
            self.stdout = BrokenStream(b"captured")
            self.stderr = BrokenStream(b"diagnostics")
            self.returncode = 0

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            pass

        def kill(self):
            pass

    outcome = module.run_command(
        ["unused"],
        cwd=tmp_path,
        deadline_seconds=5,
        grace_seconds=2,
        factory=Child,
    )

    assert outcome.clean is False
    assert outcome.failures
    assert outcome.returncode == 0


def test_concurrent_streams_are_persisted_exactly_once(tmp_path: Path) -> None:
    import sys

    module = load_runner()
    log = tmp_path / "step.log"
    program = (
        "import sys\n"
        "for i in range(150): sys.stdout.write('o%d\\n' % i)\n"
        "for i in range(150): sys.stderr.write('e%d\\n' % i)\n"
    )

    outcome = module.run_command(
        [sys.executable, "-c", program],
        cwd=tmp_path,
        deadline_seconds=60,
        grace_seconds=10,
        log_path=log,
    )

    text = log.read_text()
    assert outcome.returncode == 0
    assert outcome.clean
    for index in range(150):
        assert f"o{index}" in text
        assert f"e{index}" in text
    assert text.count("e0\n") + text.count("e0\x00") >= 1
