"""Experimental Linux stdlib worker, sent over pinned SSH. No shell commands.

Only the tool-owned service is touched. Fresh targets only; no firewall, DNS,
SSH configuration, system updates or existing service takeover.
"""

import base64
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path("/opt/proxy-recovery")
UNIT = Path("/etc/systemd/system/proxy-recovery.service")
LIMIT = 160 * 1024 * 1024


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        os.chmod(temporary, 0o600)
        json.dump(value, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def run(args, timeout=25):
    result = subprocess.run(args, capture_output=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError("REMOTE_COMMAND_FAILED")
    return result.stdout.decode("utf-8", errors="replace")


def environment(ports):
    if os.geteuid() != 0 or platform.machine() != "x86_64" or not Path("/run/systemd/system").exists():
        raise RuntimeError("PLATFORM_UNSUPPORTED")
    release = dict(
        line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line
    )
    distro, version = release.get("ID", "").strip('"'), release.get("VERSION_ID", "").strip('"')
    if (distro, version) not in (("ubuntu", "24.04"), ("debian", "12")):
        raise RuntimeError("PLATFORM_UNSUPPORTED")
    if shutil.disk_usage("/opt").free < 512 * 1024 * 1024:
        raise RuntimeError("DISK_SPACE")
    if UNIT.exists() or (ROOT / "current.json").exists():
        raise RuntimeError("TARGET_NOT_EMPTY")
    for protocol, port in ports.items():
        if protocol not in ("vless", "hysteria2") or type(port) is not int or not 1024 <= port <= 65535:
            raise RuntimeError("CONFIG_INVALID")
        kind = socket.SOCK_DGRAM if protocol == "hysteria2" else socket.SOCK_STREAM
        try:
            with socket.socket(socket.AF_INET, kind) as sock:
                sock.bind(("0.0.0.0", port))
        except OSError as exc:
            raise RuntimeError("PORT_IN_USE") from exc
    return {
        "os": distro,
        "version": version,
        "architecture": "amd64",
        "ports_available": True,
        "firewall_verified": False,
        "client_verified": False,
    }


def safe_job(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise RuntimeError("CONFIG_INVALID")
    return value


@contextmanager
def transaction_lock():
    with (ROOT / "transaction.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def service_unit(job_id):
    job_id = safe_job(job_id)
    engine = ROOT / "engines" / job_id / "sing-box"
    config = ROOT / "releases" / job_id / "server.json"
    return (
        "[Unit]\nDescription=Proxy Recovery managed proxy\nAfter=network-online.target\n"
        "[Service]\nType=simple\nDynamicUser=yes\n"
        f"LoadCredential=server.json:{config}\n"
        f"ExecStart={engine} run -c %d/server.json\n"
        "WorkingDirectory=/run/proxy-recovery\nRuntimeDirectory=proxy-recovery\n"
        "Restart=on-failure\nRestartSec=3\nNoNewPrivileges=yes\nPrivateTmp=yes\n"
        "ProtectSystem=strict\nProtectHome=yes\nPrivateDevices=yes\n"
        "ProtectKernelTunables=yes\nProtectKernelModules=yes\nProtectControlGroups=yes\n"
        # Go's interface/route discovery needs netlink sockets. A dynamic UID
        # with no capabilities can query routes but cannot administer them.
        "CapabilityBoundingSet=\nRestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK\n"
        "[Install]\nWantedBy=multi-user.target\n"
    )


def job_active(job_id):
    result = subprocess.run(
        ["systemctl", "is-active", f"proxy-recovery-job-{safe_job(job_id)}.service"],
        capture_output=True,
        timeout=10,
    )
    if result.returncode not in (0, 3, 4):
        raise RuntimeError("REMOTE_COMMAND_FAILED")
    return result.returncode == 0


def remove_owned_unit(job_id):
    expected_path = ROOT / "jobs" / job_id / "expected-unit.txt"
    current = ROOT / "current.json"
    if not UNIT.exists() and current.exists() and json.loads(current.read_text()).get("job_id") == job_id:
        raise RuntimeError("UNIT_DRIFT")
    if UNIT.is_symlink():
        raise RuntimeError("UNIT_DRIFT")
    if UNIT.exists():
        if not expected_path.exists() or UNIT.read_text() != expected_path.read_text():
            raise RuntimeError("UNIT_DRIFT")
        run(["systemctl", "stop", "proxy-recovery.service"])
        run(["systemctl", "disable", "proxy-recovery.service"])
        UNIT.unlink()
        run(["systemctl", "daemon-reload"])
    if current.exists() and json.loads(current.read_text()).get("job_id") == job_id:
        current.unlink()


def rollback(job_id):
    with transaction_lock():
        return _rollback(job_id)


def _rollback(job_id):
    """Only removes this job's exact unit, never a unit modified by someone else."""
    job = ROOT / "jobs" / safe_job(job_id)
    status = json.loads((job / "status.json").read_text())
    if status["stage"] == "server_started":
        return
    try:
        remove_owned_unit(job_id)
        status.update(stage="rolled_back", client_verified=False)
    except Exception:
        status.update(stage="recovery_required", client_verified=False, rollback_error="UNIT_OR_STOP_FAILED")
    write(job / "status.json", status)
    (job / "request.json").unlink(missing_ok=True)
    return status


def apply(job_id):
    with transaction_lock():
        return _apply(job_id)


def _apply(job_id):
    job = ROOT / "jobs" / safe_job(job_id)
    request = json.loads((job / "request.json").read_text())
    status = {"schema_version": 1, "job_id": job_id, "stage": "applying", "client_verified": False}
    write(job / "status.json", status)
    try:
        status["step"] = "preflight"
        environment(request["ports"])
        status["step"] = "materialize"
        release = ROOT / "releases" / job_id
        release.mkdir(parents=True, mode=0o700)
        artifact = next(a for a in request["payload"]["artifacts"] if a["platform"] == "linux-amd64")
        data = base64.b64decode(artifact["data"], validate=True)
        if len(data) > 48 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != artifact["sha256"]:
            raise RuntimeError("ARTIFACT_MISMATCH")
        engines = ROOT / "engines"
        engines.mkdir(mode=0o755, exist_ok=True)
        engines.chmod(0o755)
        engine_dir = engines / job_id
        engine_dir.mkdir(mode=0o755)
        engine_dir.chmod(0o755)
        engine = engine_dir / "sing-box"
        engine.write_bytes(data)
        engine.chmod(0o755)
        config = release / "server.json"
        write(config, request["config"])
        status["step"] = "engine_check"
        if "sing-box version 1.12.12" not in run([str(engine), "version"]):
            raise RuntimeError("ENGINE_CHECK_FAILED")
        run([str(engine), "check", "-c", str(config)])
        write(release / "payload.json", request["payload"])
        unit = service_unit(job_id)
        status["step"] = "register_unit"
        (job / "expected-unit.txt").write_text(unit)
        if UNIT.exists():
            raise RuntimeError("TARGET_NOT_EMPTY")
        # Exclusive creation refuses pre-existing files, including symlinks.
        with UNIT.open("x") as stream:
            stream.write(unit)
        run(["systemctl", "daemon-reload"])
        status["step"] = "service_start"
        write(job / "status.json", status)
        run(["systemctl", "enable", "--now", "proxy-recovery.service"])
        time.sleep(1)
        if run(["systemctl", "is-active", "proxy-recovery.service"]).strip() != "active":
            raise RuntimeError("ENGINE_START_FAILED")
        write(ROOT / "current.json", {"job_id": job_id, "stage": "server_started"})
        status["stage"] = "server_started"
        status["step"] = "committed"
        write(job / "status.json", status)
        # Success is committed; a timer cleanup failure cannot undo it.
        try:
            run(["systemctl", "stop", f"proxy-recovery-rollback-{job_id}.timer"])
        except Exception:
            pass
    except Exception as exc:
        code = str(exc) if isinstance(exc, RuntimeError) else "REMOTE_EXECUTION_FAILED"
        status.update(stage="failed", error={"code": code})
        write(job / "status.json", status)
        _rollback(job_id)
    finally:
        # Request duplicates secrets already held in the managed release.
        (job / "request.json").unlink(missing_ok=True)


def dispatch(request):
    action = request.get("action")
    if action == "doctor":
        return environment(request["ports"])
    if action == "status":
        path = ROOT / "jobs" / safe_job(request["job_id"]) / "status.json"
        if not path.exists():
            raise RuntimeError("JOB_NOT_FOUND")
        return json.loads(path.read_text())
    if action == "backup":
        current = json.loads((ROOT / "current.json").read_text())
        return json.loads((ROOT / "releases" / safe_job(current["job_id"]) / "payload.json").read_text())
    if action == "reconcile":
        if request.get("allow_write") is not True:
            raise RuntimeError("WRITE_NOT_AUTHORIZED")
        job_id = safe_job(request["job_id"])
        if os.geteuid() != 0 or job_active(job_id):
            raise RuntimeError("TARGET_BUSY")
        with transaction_lock():
            if job_active(job_id):
                raise RuntimeError("TARGET_BUSY")
            result = _rollback(job_id)
            run(["systemctl", "stop", f"proxy-recovery-rollback-{job_id}.timer"])
            return result
    if action == "uninstall":
        if request.get("allow_write") is not True:
            raise RuntimeError("WRITE_NOT_AUTHORIZED")
        job_id = safe_job(request["job_id"])
        if os.geteuid() != 0:
            raise RuntimeError("PLATFORM_UNSUPPORTED")
        with transaction_lock():
            current = ROOT / "current.json"
            if not current.exists() or json.loads(current.read_text()).get("job_id") != job_id:
                raise RuntimeError("PLAN_DRIFT")
            remove_owned_unit(job_id)
            status = {"schema_version": 1, "job_id": job_id, "stage": "uninstalled", "backups_retained": True}
            write(ROOT / "jobs" / job_id / "status.json", status)
            return status
    if action != "submit":
        raise RuntimeError("ACTION_NOT_ALLOWED")
    job_id = safe_job(request["job_id"])
    # A response can be lost after the detached job started. Query before fresh
    # target checks, and never enqueue a second copy of an existing job.
    prior_path = ROOT / "jobs" / job_id / "status.json"
    if prior_path.exists():
        return json.loads(prior_path.read_text())
    environment(request["ports"])
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.geteuid():
        raise RuntimeError("UNSAFE_PATH")
    # Search permission allows the dynamic service UID to reach public engine
    # bytes. jobs/ and releases/ remain root-only; configuration uses credentials.
    ROOT.chmod(0o711)
    lock_path = ROOT / "submit.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for prior in (ROOT / "jobs").glob("*/status.json") if (ROOT / "jobs").exists() else []:
            state = json.loads(prior.read_text())
            if state.get("stage") in ("queued", "applying", "recovery_required"):
                if state["job_id"] == job_id:
                    return state
                raise RuntimeError("TARGET_BUSY")
        job = ROOT / "jobs" / job_id
        if job.exists():
            raise RuntimeError("JOB_REQUIRES_REVIEW")
        job.mkdir(parents=True, mode=0o700)
        worker = job / "worker.py"
        worker.write_text(Path(__file__).read_text())
        write(job / "request.json", request)
        status = {"schema_version": 1, "job_id": job_id, "stage": "queued", "client_verified": False}
        write(job / "status.json", status)
        try:
            return schedule(job_id, worker, status)
        except Exception:
            status.update(stage="recovery_required", error={"code": "SUBMISSION_UNCERTAIN"})
            write(job / "status.json", status)
            # Do not disarm a timer after a possibly accepted detached job.
            return status


def schedule(job_id, worker, status):
    # Arm and verify recovery BEFORE the detached apply job can create a service.
    run(
        [
            "systemd-run",
            f"--unit=proxy-recovery-rollback-{job_id}",
            "--on-active=180s",
            "/usr/bin/python3",
            str(worker),
            "rollback",
            job_id,
        ]
    )
    run(["systemctl", "is-active", f"proxy-recovery-rollback-{job_id}.timer"])
    run(
        [
            "systemd-run",
            f"--unit=proxy-recovery-job-{job_id}",
            "--property=RuntimeMaxSec=150",
            "/usr/bin/python3",
            str(worker),
            "apply",
            job_id,
        ]
    )
    return status


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) == 3 and sys.argv[1] in ("apply", "rollback"):
        (apply if sys.argv[1] == "apply" else rollback)(sys.argv[2])
    else:
        try:
            raw = sys.stdin.buffer.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise RuntimeError("SIZE_LIMIT")
            print(json.dumps({"ok": True, "result": dispatch(json.loads(raw))}))
        except Exception as exc:
            code = str(exc) if isinstance(exc, RuntimeError) else "REMOTE_EXECUTION_FAILED"
            print(json.dumps({"ok": False, "error": {"code": code}}))
            sys.exit(1)
