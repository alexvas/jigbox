"""Synthetic live-container identity and isolation regressions."""

import json
from pathlib import Path

import pytest

from tests.test_jigbox_rename_runner import (
    IMAGE_ID,
    Recorder,
    _results,
    _run,
    _success_script,
    load_runner,
    options_for,
)


def inspection(options):
    cache = options.workspace.parent / "synthetic-cache"
    projection = cache / "projects/test/runtime/projection.toml"
    artifact = cache / "runtime-artifacts/blobs/abc"
    for path in (projection, artifact):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return {
        "Id": "b" * 64,
        "Image": IMAGE_ID,
        "State": {"Running": True},
        "Config": {"WorkingDir": str(options.workspace)},
        "Mounts": [
            {
                "Type": "bind",
                "Source": str(source),
                "Destination": destination,
                "RW": writable,
            }
            for source, destination, writable in (
                (options.workspace, str(options.workspace), True),
                (options.extra_workspace, str(options.extra_workspace), True),
                (options.pi_home, "/home/dev/.pi", True),
                (projection, "/run/jigbox/jigbox.runtime.toml", False),
                (artifact, "/run/jigbox/runtime-artifacts/abc", False),
            )
        ],
    }


@pytest.mark.parametrize(
    "defect",
    [
        "primary",
        "extra",
        "destination",
        "home",
        "projection",
        "artifact",
        "workdir",
        "cache",
        "image",
        "stopped",
        "missing-projection",
        "missing-artifact",
        "directory-artifact",
        "duplicate",
        "wrong-container",
        "wrong-extra-destination",
        "missing-readonly",
    ],
)
def test_mount_contract_fails_closed(tmp_path, defect):
    module = load_runner()
    options = options_for(module, tmp_path)
    data = inspection(options)
    if defect in ("primary", "extra"):
        del data["Mounts"][0 if defect == "primary" else 1]
    elif defect == "destination":
        data["Mounts"][0]["Destination"] = "/wrong"
    elif defect == "home":
        data["Mounts"][2]["Source"] = "/working/.pi"
    elif defect in ("projection", "artifact"):
        data["Mounts"][3 if defect == "projection" else 4]["RW"] = True
    elif defect == "workdir":
        data["Config"]["WorkingDir"] = "/wrong"
    elif defect == "cache":
        data["Mounts"].append(
            {"Type": "bind", "Source": "/cache", "Destination": "/cache", "RW": True}
        )
    elif defect == "image":
        data["Image"] = "sha256:" + "c" * 64
    elif defect in ("missing-projection", "missing-artifact"):
        del data["Mounts"][3 if defect == "missing-projection" else 4]
    elif defect == "directory-artifact":
        data["Mounts"][4]["Source"] = str(options.workspace.parent / "synthetic-cache")
    elif defect == "duplicate":
        data["Mounts"].append(data["Mounts"][0])
    elif defect == "wrong-container":
        data["Id"] = "c" * 64
    elif defect == "wrong-extra-destination":
        data["Mounts"][1]["Destination"] = "/wrong"
    elif defect == "missing-readonly":
        del data["Mounts"][3]["RW"]
    else:
        data["State"]["Running"] = False
    options.output_dir.mkdir()
    logs = options.output_dir / "logs"
    logs.mkdir()

    def recorder(*args, **kwargs):
        return module.CommandOutcome(0, json.dumps([data]).encode(), b"", False, True)

    context = module.AcceptanceContext(
        options,
        recorder,
        tmp_path,
        {},
        {"mounts": module.StepRecord("mounts")},
        logs,
        image_id=IMAGE_ID,
        container="b" * 64,
    )
    module._step_mounts(context)
    assert context.records["mounts"].status == "failed"


def test_verification_builder_has_explicit_resource_bindings(tmp_path):
    module = load_runner()
    command = module.runtime_verification_command(
        tmp_path,
        image=IMAGE_ID,
        container="b" * 64,
        runtime_projection=Path("/projection.toml"),
    )
    assert command[command.index("--image") + 1] == IMAGE_ID
    assert command[command.index("--container") + 1] == "b" * 64
    assert command[command.index("--runtime-projection") + 1] == "/projection.toml"


def test_live_launch_ignores_unrelated_container_and_forces_home(tmp_path):
    module = load_runner()
    options = options_for(module, tmp_path)

    class LiveRecorder(Recorder):
        def __call__(self, argv, **kwargs):
            outcome = super().__call__(argv, **kwargs)
            if tuple(argv[:4]) == ("docker", "ps", "--no-trunc", "--quiet"):
                return module.CommandOutcome(
                    0, (("c" * 64) + "\n" + "b" * 64).encode(), b"", False, True
                )
            if tuple(argv[:2]) == ("docker", "inspect"):
                assert not self.stopped.is_set(), "inspected after foreground exited"
                if argv[-1] == "c" * 64:
                    data = json.loads(outcome.stdout)
                    data[0]["Id"] = "c" * 64
                    data[0]["Config"]["Cmd"] = ["sh", "-c", "unrelated"]
                    return module.CommandOutcome(
                        0, json.dumps(data).encode(), b"", False, True
                    )
            return outcome

    recorder = LiveRecorder(module=module, script=_success_script())
    assert _run(module, options, recorder, environ={"HOME": "/working/home"}) == 0
    assert recorder.launch_environment["HOME"] == str(options.pi_home.parent)
    assert f"HOME={options.pi_home.parent}" in recorder.launch_argv
    assert recorder.launch_argv[recorder.launch_argv.index("--image") + 1] == IMAGE_ID
    stops = [argv for argv in recorder.calls if argv[:2] == ("docker", "stop")]
    assert len(stops) == 1 and stops[0][-1] == "b" * 64
    assert not any("ancestor=" in part for argv in recorder.calls for part in argv)
    imported = next(argv for argv in recorder.calls if argv[:2] == ("docker", "run"))
    assert IMAGE_ID in imported and "jigbox:latest" not in imported
    verified = next(argv for argv in recorder.calls if "verify" in argv)
    assert verified[verified.index("--image") + 1] == IMAGE_ID
    assert verified[verified.index("--container") + 1] == "b" * 64
    assert "--runtime-projection" in verified


@pytest.mark.parametrize(
    "failure",
    [
        "exit",
        "close",
        "timeout",
        "interrupt",
        "mount-error",
        "stop-error",
        "operation-plus-stop",
    ],
)
def test_foreground_failure_and_independent_cleanup(tmp_path, failure):
    module = load_runner()
    options = options_for(module, tmp_path)

    class FailingRecorder(Recorder):
        def __call__(self, argv, **kwargs):
            result = super().__call__(argv, **kwargs)
            if "run" in argv and "docker/jigbox.py" in argv:
                if failure == "interrupt":
                    raise KeyboardInterrupt("foreground interrupted")
                return module.CommandOutcome(
                    7 if failure in ("exit", "operation-plus-stop") else 0,
                    b"",
                    b"",
                    failure == "timeout",
                    failure != "close",
                )
            if tuple(argv[:2]) == ("docker", "stop") and failure in (
                "stop-error",
                "operation-plus-stop",
            ):
                raise OSError("stop failed after releasing synthetic foreground")
            if tuple(argv[:2]) == ("docker", "inspect") and "-foreground" not in str(
                kwargs.get("log_path", "")
            ):
                if failure == "mount-error" and "mounts" in str(
                    kwargs.get("log_path", "")
                ):
                    raise OSError("mount inspection failed")
            return result

    recorder = FailingRecorder(module=module, script=_success_script())
    status = _run(module, options, recorder)
    assert status != 0
    if failure == "interrupt":
        assert status == 130
    if failure == "operation-plus-stop":
        assert status == 7
        assert _results(options)["steps"]["launch"]["observations"]["cleanup_failures"]
    assert recorder.stopped.is_set()
    assert _results(options)["outcome"] != "success"
    assert len([argv for argv in recorder.calls if argv[:2] == ("docker", "stop")]) == 1


def test_unmatched_container_and_early_exit_never_grant_stop_authority(tmp_path):
    module = load_runner()
    options = options_for(module, tmp_path)
    options.output_dir.mkdir()
    logs = options.output_dir / "logs"
    logs.mkdir()
    calls = []

    def run(argv, **kwargs):
        calls.append(tuple(argv))
        if argv[:2] == ["docker", "images"]:
            payload = IMAGE_ID.encode()
        elif argv[:2] == ["docker", "ps"]:
            payload = ("c" * 64).encode()
        elif argv[:2] == ["docker", "inspect"]:
            data = inspection(options)
            data["Id"] = "c" * 64
            data["Config"]["Cmd"] = ["unrelated"]
            payload = json.dumps([data]).encode()
        else:
            payload = b""
        return module.CommandOutcome(0, payload, b"", False, True)

    context = module.AcceptanceContext(
        options,
        run,
        tmp_path,
        {},
        {"launch": module.StepRecord("launch")},
        logs,
        image_id=IMAGE_ID,
    )
    module._step_launch(context, None)
    module._stop_launched_container(context)
    assert context.records["launch"].status == "failed"
    assert not context.container
    assert not any(argv[:2] == ("docker", "stop") for argv in calls)


def test_repeat_cleanup_has_no_new_stop_or_join_budget(tmp_path):
    module = load_runner()
    options = options_for(module, tmp_path)
    options.output_dir.mkdir()
    logs = options.output_dir / "logs"
    logs.mkdir()
    calls = []

    def run(argv, **kwargs):
        calls.append(tuple(argv))
        return module.CommandOutcome(0, b"", b"", False, True)

    class Pending:
        def join(self, timeout):
            calls.append(("join", timeout))

        def is_alive(self):
            return True

    record = module.StepRecord("launch", status="failed", reason="original operation")
    context = module.AcceptanceContext(
        options,
        run,
        tmp_path,
        {},
        {"launch": record},
        logs,
        image_id=IMAGE_ID,
        container="b" * 64,
    )
    context.launch_thread = Pending()
    module._stop_launched_container(context)
    first = list(calls)
    module._stop_launched_container(context)
    assert calls == first
    assert record.status == "failed" and record.reason == "original operation"
    assert record.observations["cleanup_failures"]
