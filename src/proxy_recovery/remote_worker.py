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


def rollback(job_id):
    """Only removes this job's exact unit, never a unit modified by someone else."""
    job = ROOT / "jobs" / safe_job(job_id)
    status = json.loads((job / "status.json").read_text())
    if status["stage"] == "server_started":
        return
    expected = (job / "expected-unit.txt").read_text() if (job / "expected-unit.txt").exists() else None
    if expected and UNIT.exists() and UNIT.read_text() == expected:
        run(["systemctl", "stop", "proxy-recovery.service"])
        run(["systemctl", "disable", "proxy-recovery.service"])
        UNIT.unlink()
        run(["systemctl", "daemon-reload"])
        current = ROOT / "current.json"
        if current.exists() and json.loads(current.read_text()).get("job_id") == job_id:
            current.unlink()
    status.update(stage="rolled_back", client_verified=False)
    write(job / "status.json", status)


def apply(job_id):
    job = ROOT / "jobs" / safe_job(job_id)
    request = json.loads((job / "request.json").read_text())
    status = {"schema_version": 1, "job_id": job_id, "stage": "applying", "client_verified": False}
    write(job / "status.json", status)
    try:
        environment(request["ports"])
        release = ROOT / "releases" / job_id
        release.mkdir(parents=True, mode=0o700)
        artifact = next(a for a in request["payload"]["artifacts"] if a["platform"] == "linux-amd64")
        data = base64.b64decode(artifact["data"], validate=True)
        if len(data) > 48 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != artifact["sha256"]:
            raise RuntimeError("ARTIFACT_MISMATCH")
        engine = release / "sing-box"
        engine.write_bytes(data)
        engine.chmod(0o700)
        config = release / "server.json"
        write(config, request["config"])
        if "sing-box version 1.12.12" not in run([str(engine), "version"]):
            raise RuntimeError("ENGINE_CHECK_FAILED")
        run([str(engine), "check", "-c", str(config)])
        write(release / "payload.json", request["payload"])
        unit = (
            "[Unit]\nDescription=Proxy Recovery managed proxy\nAfter=network-online.target\n"
            "[Service]\nType=simple\n"
            f"ExecStart={engine} run -c {config}\n"
            "Restart=on-failure\nRestartSec=3\nNoNewPrivileges=yes\nPrivateTmp=yes\n"
            "ProtectSystem=strict\nProtectHome=yes\nDynamicUser=yes\n"
            f"BindReadOnlyPaths={release}\n"
            "[Install]\nWantedBy=multi-user.target\n"
        )
        # DynamicUser requires read access; secrets remain root-only through systemd credentials.
        # Use root service in this alpha instead; service privilege reduction is a release blocker for stable.
        unit = unit.replace("DynamicUser=yes\n", "")
        (job / "expected-unit.txt").write_text(unit)
        if UNIT.exists():
            raise RuntimeError("TARGET_NOT_EMPTY")
        # Exclusive creation refuses pre-existing files, including symlinks.
        with UNIT.open("x") as stream:
            stream.write(unit)
        run(["systemctl", "daemon-reload"])
        run(["systemctl", "enable", "--now", "proxy-recovery.service"])
        time.sleep(1)
        if run(["systemctl", "is-active", "proxy-recovery.service"]).strip() != "active":
            raise RuntimeError("ENGINE_START_FAILED")
        write(ROOT / "current.json", {"job_id": job_id, "stage": "server_started"})
        status["stage"] = "server_started"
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
        rollback(job_id)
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
    if action != "submit":
        raise RuntimeError("ACTION_NOT_ALLOWED")
    environment(request["ports"])
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.geteuid():
        raise RuntimeError("UNSAFE_PATH")
    job_id = safe_job(request["job_id"])
    lock_path = ROOT / "submit.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for prior in (ROOT / "jobs").glob("*/status.json") if (ROOT / "jobs").exists() else []:
            state = json.loads(prior.read_text())
            if state.get("stage") in ("queued", "applying"):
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
