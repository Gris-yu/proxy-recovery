"""Loopback-only real-engine adapter. No system services or firewall changes."""

import base64
import os
import socket
import subprocess
import time
from pathlib import Path

import psutil

from .errors import RecoveryError
from .models import HostProfile, Payload
from .permissions import private_directory
from .render import server_config
from .storage import atomic_write, canonical, load_json


def check_engine(binary: Path, config: Path):
    for args in ([str(binary), "version"], [str(binary), "check", "-c", str(config)]):
        try:
            result = subprocess.run(args, capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RecoveryError("ENGINE_CHECK_FAILED") from exc
        if result.returncode or (args[-1] == "version" and b"sing-box version 1.12.12" not in result.stdout):
            raise RecoveryError("ENGINE_CHECK_FAILED")


def platform_name():
    import platform

    if platform.machine().lower() not in ("amd64", "x86_64"):
        raise RecoveryError("PLATFORM_UNSUPPORTED")
    return "windows-amd64" if os.name == "nt" else "linux-amd64"


def materialize(payload: Payload, host: HostProfile, directory: Path):
    matches = [a for a in payload.artifacts if a.platform == host.platform]
    if not matches:
        raise RecoveryError("ARTIFACT_MISSING")
    private_directory(directory, exist_ok=False)
    binary = directory / ("sing-box.exe" if host.platform == "windows-amd64" else "sing-box")
    atomic_write(binary, base64.b64decode(matches[0].data, validate=True))
    os.chmod(binary, 0o700)
    config = directory / "server.json"
    atomic_write(config, canonical(server_config(payload, host)))
    check_engine(binary, config)
    return binary, config


def spawn(binary: Path, config: Path, *, on_started=None):
    options = (
        {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    )
    process = subprocess.Popen(
        [str(binary), "run", "-c", str(config)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **options,
    )
    try:
        info = psutil.Process(process.pid)
        result = {"pid": process.pid, "created": info.create_time(), "binary": str(binary.resolve())}
    except psutil.Error as exc:
        raise RecoveryError("ENGINE_START_FAILED") from exc
    try:
        if on_started:
            on_started(result)
        time.sleep(0.4)
        if process.poll() is not None:
            raise RecoveryError("ENGINE_START_FAILED")
    except BaseException:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        raise
    return result


def owned_process(record):
    try:
        proc = psutil.Process(record["pid"])
        if abs(proc.create_time() - record["created"]) > 0.01:
            return None
        if Path(proc.exe()).resolve() != Path(record["binary"]).resolve():
            return None
        if proc.status() == psutil.STATUS_ZOMBIE:
            return None
        return proc
    except psutil.Error:
        return None


def terminate(record):
    proc = owned_process(record)
    if proc:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except psutil.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def status(root: Path):
    path = root / "current.json"
    if not path.exists():
        return {"stage": "absent", "running": False}
    record = load_json(path)
    return {
        "stage": "running" if owned_process(record["process"]) else "stopped",
        "running": bool(owned_process(record["process"])),
        "job_id": record["job_id"],
        "client_verified": record.get("client_verified", False),
    }


def stop(root: Path):
    from .service import target_lock

    with target_lock(root):
        record = load_json(root / "current.json")
        terminate(record["process"])
        return status(root)


def preflight(host: HostProfile, ports):
    if host.transport != "local" or host.platform != platform_name():
        raise RecoveryError("PLATFORM_UNSUPPORTED")
    for protocol, port in ports.items():
        socktype = socket.SOCK_DGRAM if protocol == "hysteria2" else socket.SOCK_STREAM
        try:
            with socket.socket(socket.AF_INET, socktype) as sock:
                sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RecoveryError("PORT_IN_USE") from exc
    return {"platform": platform_name(), "loopback_only": True, "ports_available": True}


def deploy(payload: Payload, host: HostProfile, root: Path, job_id: str, ports):
    from .storage import digest

    private_directory(root)
    if root.is_symlink():
        raise RecoveryError("UNSAFE_PATH")
    previous = load_json(root / "current.json") if (root / "current.json").exists() else None
    if previous and previous["job_id"] == job_id:
        return status(root)
    if previous and owned_process(previous["process"]):
        raise RecoveryError("TARGET_NOT_EMPTY")
    preflight(host, ports)
    directory = root / "releases" / job_id
    binary, config = materialize(payload, host, directory)
    # Save recovery input before launch; a controller interruption cannot leave
    # a running engine whose logical configuration was never saved.
    atomic_write(directory / "payload.json", canonical(payload.model_dump()))
    record = None
    try:
        record = spawn(
            binary,
            config,
            on_started=lambda process: atomic_write(
                directory / "process.json", canonical({"process": process})
            ),
        )
        current = {
            "job_id": job_id,
            "process": record,
            "config_sha256": digest(config.read_bytes()),
            "client_verified": False,
        }
        atomic_write(root / "current.json", canonical(current), overwrite=True)
        return status(root)
    except BaseException:
        if record:
            terminate(record)
        raise


def backup_payload(root: Path) -> Payload:
    record = load_json(root / "current.json")
    return Payload.model_validate_json((root / "releases" / record["job_id"] / "payload.json").read_bytes())


def uninstall(root: Path, job_id: str):
    from .service import target_lock

    with target_lock(root):
        current = root / "current.json"
        record = load_json(current)
        if record["job_id"] != job_id:
            raise RecoveryError("PLAN_DRIFT")
        terminate(record["process"])
        current.unlink()
        job_path = root / "jobs" / (job_id + ".json")
        job = load_json(job_path)
        job.update(stage="uninstalled", client_verified=False)
        atomic_write(job_path, canonical(job), overwrite=True)
        return {"stage": "uninstalled", "backups_retained": True}
