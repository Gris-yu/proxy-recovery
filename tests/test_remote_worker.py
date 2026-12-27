"""Worker transaction tests with a fake systemd command boundary, not VM acceptance."""

import base64
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from proxy_recovery import lab


@pytest.fixture
def worker(tmp_path, monkeypatch):
    if sys.platform == "win32":
        monkeypatch.setitem(
            sys.modules, "fcntl", SimpleNamespace(LOCK_EX=2, LOCK_NB=4, LOCK_UN=8, flock=lambda *a: None)
        )
    path = Path(lab.__file__).with_name("remote_worker.py")
    spec = importlib.util.spec_from_file_location("worker_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = tmp_path / "opt"
    module.UNIT = tmp_path / "proxy-recovery.service"
    # The environment boundary is stubbed; ownership checks still require the
    # actual test account. Windows has no geteuid and reports file owner UID 0.
    if not hasattr(module.os, "geteuid"):
        monkeypatch.setattr(module.os, "geteuid", lambda: tmp_path.stat().st_uid, raising=False)
    monkeypatch.setattr(module, "environment", lambda ports: {"ports_available": True})
    monkeypatch.setattr(module.time, "sleep", lambda *args: None)
    calls = []

    def run(args, timeout=25):
        calls.append(args)
        if args[-1] == "version":
            return "sing-box version 1.12.12"
        return "active"

    monkeypatch.setattr(module, "run", run)
    return module, calls


def request(recovery):
    from proxy_recovery.render import server_config
    from proxy_recovery.service import host_from

    payload, _, _, host_path = recovery
    payload.artifacts[0].platform = "linux-amd64"
    return {
        "action": "submit",
        "job_id": "a" * 32,
        "ports": payload.spec.ports,
        "payload": payload.model_dump(),
        "config": server_config(payload, host_from(host_path)),
    }


def test_timer_armed_before_detached_job(worker, recovery):
    module, calls = worker
    result = module.dispatch(request(recovery))
    assert result["stage"] == "queued"
    assert calls[0][0] == "systemd-run" and "--on-active=180s" in calls[0]
    assert calls[1][:2] == ["systemctl", "is-active"]
    assert calls[2][0] == "systemd-run" and "--property=RuntimeMaxSec=150" in calls[2]


def test_commit_and_same_job_status(worker, recovery):
    module, _ = worker
    req = request(recovery)
    module.dispatch(req)
    module.apply(req["job_id"])
    status = module.dispatch({"action": "status", "job_id": req["job_id"]})
    assert status["stage"] == "server_started"
    assert not status["client_verified"]
    assert module.UNIT.exists()
    module.rollback(req["job_id"])
    assert module.UNIT.exists(), "timer must not roll back a committed success"


def test_failure_rolls_back_owned_service(worker, recovery, monkeypatch):
    module, calls = worker
    req = request(recovery)
    module.dispatch(req)
    original_run = module.run

    def fail_start(args, timeout=25):
        if args[:3] == ["systemctl", "enable", "--now"]:
            raise RuntimeError("REMOTE_COMMAND_FAILED")
        return original_run(args, timeout)

    monkeypatch.setattr(module, "run", fail_start)
    module.apply(req["job_id"])
    status = module.dispatch({"action": "status", "job_id": req["job_id"]})
    assert status["stage"] == "rolled_back"
    assert not module.UNIT.exists()
    assert ["systemctl", "stop", "proxy-recovery.service"] in calls


def test_failed_engine_never_installs_unit(worker, recovery):
    module, calls = worker
    req = request(recovery)
    req["payload"]["artifacts"][0]["data"] = base64.b64encode(b"bad").decode()
    module.dispatch(req)
    module.apply(req["job_id"])
    status = module.dispatch({"action": "status", "job_id": req["job_id"]})
    assert status["stage"] == "rolled_back"
    assert not module.UNIT.exists()
    assert not any(c[:2] == ["systemctl", "enable"] for c in calls)


def test_worker_rejects_unknown_action_and_path_traversal(worker):
    module, _ = worker
    with pytest.raises(RuntimeError, match="ACTION_NOT_ALLOWED"):
        module.dispatch({"action": "shell", "command": "anything"})
    with pytest.raises(RuntimeError, match="CONFIG_INVALID"):
        module.dispatch({"action": "status", "job_id": "../../etc/passwd"})
    with pytest.raises(RuntimeError, match="JOB_NOT_FOUND"):
        module.dispatch({"action": "status", "job_id": "b" * 32})


def test_uncertain_submit_queries_remote_before_retry(tmp_path, recovery, monkeypatch):
    from proxy_recovery import remote, service
    from proxy_recovery.models import Plan

    payload, key, sealed, host_file = recovery
    payload.artifacts[0].platform = "linux-amd64"
    result = service.plan_recovery(sealed, key, host_file, tmp_path / "plan.json")
    plan = Plan.model_validate(result)
    host = service.host_from(host_file)
    calls = []

    def invoke(host, request):
        calls.append(request["action"])
        return {"stage": "queued", "job_id": plan.plan_id}

    monkeypatch.setattr(remote, "invoke", invoke)
    status = remote.apply_remote(payload, host, plan, tmp_path / "state")
    assert status["stage"] == "queued"
    assert calls == ["status"]


def test_foreign_unit_is_not_removed_or_reported_rolled_back(worker, recovery):
    module, _ = worker
    req = request(recovery)
    module.dispatch(req)
    module.UNIT.write_text("[Service]\nExecStart=/operator/service\n")
    result = module.rollback(req["job_id"])
    assert result["stage"] == "recovery_required"
    assert "/operator/service" in module.UNIT.read_text()


def test_submission_failure_remains_reviewable(worker, recovery, monkeypatch):
    module, _ = worker

    def fail(*args, **kwargs):
        raise RuntimeError("REMOTE_COMMAND_FAILED")

    monkeypatch.setattr(module, "run", fail)
    result = module.dispatch(request(recovery))
    assert result["stage"] == "recovery_required"
    assert result["error"]["code"] == "SUBMISSION_UNCERTAIN"
    # Duplicate submissions only read the same receipt.
    assert module.dispatch(request(recovery)) == result


def test_unit_uses_dynamic_user_and_systemd_credentials(worker):
    module, _ = worker
    text = module.service_unit("d" * 32)
    assert "DynamicUser=yes" in text
    assert "LoadCredential=server.json:" in text
    assert "-c %d/server.json" in text
    assert "CapabilityBoundingSet=\n" in text
    assert "AF_NETLINK" in text
    assert "User=root" not in text


def test_uninstall_checks_exact_unit_and_retains_backups(worker, recovery, monkeypatch):
    module, _ = worker
    req = request(recovery)
    module.dispatch(req)
    module.apply(req["job_id"])
    monkeypatch.setattr(module.os, "geteuid", lambda: 0)
    operation = {"action": "uninstall", "job_id": req["job_id"], "allow_write": True}
    original = module.UNIT.read_text()
    module.UNIT.write_text(original + "#changed\n")
    with pytest.raises(RuntimeError, match="UNIT_DRIFT"):
        module.dispatch(operation)
    module.UNIT.write_text(original)
    result = module.dispatch(operation)
    assert result["stage"] == "uninstalled" and result["backups_retained"]
    assert not module.UNIT.exists()
    assert (module.ROOT / "releases" / req["job_id"] / "payload.json").exists()
