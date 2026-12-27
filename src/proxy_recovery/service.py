import datetime as dt
import os
import socket
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import bundle, lab
from .errors import RecoveryError
from .models import HostProfile, Payload, Plan, ServiceSpec
from .permissions import private_directory
from .probe import https_through_proxy
from .render import client_config, ports_for
from .storage import atomic_write, canonical, digest, load_json


def host_from(path: Path) -> HostProfile:
    return HostProfile.model_validate(load_json(path))


def host_digest(host: HostProfile):
    value = host.model_dump()
    # Trust-store changes invalidate the plan; private keys are never read here.
    if host.known_hosts:
        value["known_hosts_sha256"] = digest(Path(host.known_hosts).read_bytes())
    return digest(canonical(value))


@contextmanager
def target_lock(state: Path):
    """OS lock releases after crashes; lock file alone never means 'busy'."""
    private_directory(state)
    with (state / "operation.lock").open("a+b") as stream:
        stream.seek(0)
        if os.fstat(stream.fileno()).st_size == 0:
            stream.write(b"0")
        stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RecoveryError("TARGET_BUSY", True) from exc
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def create_bundle(spec_path: Path, key: Path, output: Path, artifacts: list):
    spec = ServiceSpec.model_validate(load_json(spec_path))
    payload = Payload(
        created_utc=bundle.now(),
        spec=spec,
        identity=bundle.new_identity(spec),
        artifacts=[bundle.artifact(Path(p), platform, sha) for platform, p, sha in artifacts],
    )
    bundle.seal(payload, key, output)
    return bundle.summary(payload)


def plan_recovery(bundle_path: Path, key: Path, host_path: Path, output: Path):
    payload, host = bundle.open_bundle(bundle_path, key), host_from(host_path)
    if host.platform not in [a.platform for a in payload.artifacts]:
        raise RecoveryError("ARTIFACT_MISSING")
    clock = dt.datetime.now(dt.timezone.utc)
    plan = Plan(
        plan_id=uuid.uuid4().hex,
        created_utc=clock.isoformat(),
        expires_utc=(clock + dt.timedelta(minutes=30)).isoformat(),
        bundle_sha256=digest(bundle_path.read_bytes()),
        host_sha256=host_digest(host),
        target=host.name,
        platform=host.platform,
        service=payload.spec.name,
        ports=ports_for(payload, host),
        changes=[
            "install isolated managed release",
            "validate generated config",
            "start proxy",
            "export client configuration separately; client proof required",
        ],
    )
    atomic_write(output, canonical(plan.model_dump()))
    return plan.model_dump()


def validate_plan(plan_path: Path, bundle_path: Path, key: Path, host_path: Path):
    plan = Plan.model_validate(load_json(plan_path))
    if dt.datetime.now(dt.timezone.utc) >= dt.datetime.fromisoformat(plan.expires_utc):
        raise RecoveryError("PLAN_EXPIRED")
    host = host_from(host_path)
    if digest(bundle_path.read_bytes()) != plan.bundle_sha256 or host_digest(host) != plan.host_sha256:
        raise RecoveryError("PLAN_DRIFT")
    payload = bundle.open_bundle(bundle_path, key)
    if (plan.target, plan.service, plan.platform, plan.ports) != (
        host.name,
        payload.spec.name,
        host.platform,
        ports_for(payload, host),
    ):
        raise RecoveryError("PLAN_DRIFT")
    return plan, payload, host


def apply_plan(
    plan_path: Path, bundle_path: Path, key: Path, host_path: Path, state: Path, *, allow_write=False
):
    plan, payload, host = validate_plan(plan_path, bundle_path, key, host_path)
    if not allow_write:
        raise RecoveryError("WRITE_NOT_AUTHORIZED")
    if host.transport == "ssh":
        from .remote import apply_remote

        return apply_remote(payload, host, plan, state)
    with target_lock(state):
        jobs = state / "jobs"
        job_path = jobs / (plan.plan_id + ".json")
        if job_path.exists():
            record = load_json(job_path)
            if record["stage"] in ("server_started", "client_verified"):
                return {**record, "live": lab.status(state)}
            raise RecoveryError("JOB_REQUIRES_REVIEW")
        record = {
            "schema_version": 1,
            "job_id": plan.plan_id,
            "target": host.name,
            "stage": "applying",
            "client_verified": False,
            "bundle_sha256": plan.bundle_sha256,
            "host_sha256": plan.host_sha256,
        }
        atomic_write(job_path, canonical(record))
        try:
            lab.deploy(payload, host, state, plan.plan_id, plan.ports)
            record["stage"] = "server_started"
            atomic_write(job_path, canonical(record), overwrite=True)
            return record
        except BaseException as exc:
            record.update(
                stage="failed",
                error={"code": exc.code if isinstance(exc, RecoveryError) else "EXECUTION_FAILED"},
            )
            atomic_write(job_path, canonical(record), overwrite=True)
            raise


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def verify_client(
    bundle_path: Path,
    key: Path,
    host_path: Path,
    directory: Path,
    protocol: str,
    url: str,
    *,
    ca_file: str | None = None,
    state: Path | None = None,
):
    evidence = {
        "schema_version": 1,
        "checked_utc": bundle.now(),
        "protocol": protocol,
        "historical_only": True,
        "success": False,
        "probe_url_sha256": digest(url.encode()),
    }
    try:
        evidence.update(
            bundle_sha256=digest(bundle_path.read_bytes()), host_sha256=host_digest(host_from(host_path))
        )
        result = _verify_client(bundle_path, key, host_path, directory, protocol, url, ca_file=ca_file)
        evidence.update(success=True, **result)
        return {**result, "checked_utc": evidence["checked_utc"], "historical_only": True}
    except Exception as exc:
        evidence["error"] = {"code": exc.code if isinstance(exc, RecoveryError) else "PROBE_FAILED"}
        raise
    finally:
        if state is not None:
            private_directory(state)
            atomic_write(state / "verification" / (uuid.uuid4().hex + ".json"), canonical(evidence))


def _verify_client(bundle_path, key, host_path, directory, protocol, url, *, ca_file=None):
    payload, host = bundle.open_bundle(bundle_path, key), host_from(host_path)
    local = host.model_copy(update={"platform": lab.platform_name()})
    # Client runs on the controller; its binary must also be available in the bundle.
    private_directory(directory, exist_ok=False)
    matches = [a for a in payload.artifacts if a.platform == local.platform]
    if not matches:
        raise RecoveryError("ARTIFACT_MISSING")
    import base64

    binary = directory / ("sing-box.exe" if os.name == "nt" else "sing-box")
    atomic_write(binary, base64.b64decode(matches[0].data, validate=True))
    os.chmod(binary, 0o700)
    port = free_port()
    config = directory / "client.json"
    atomic_write(config, canonical(client_config(payload, host, protocol, port)))
    process = None
    try:
        lab.check_engine(binary, config)
        process = lab.spawn(binary, config)
        deadline = time.monotonic() + 20
        while True:
            try:
                result = https_through_proxy(port, url, ca_file=ca_file, timeout=6)
                return {"protocol": protocol, "stage": "client_verified", **result}
            except RecoveryError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.3)
    finally:
        if process:
            lab.terminate(process)
        # The probe's private client profile is not needed after the process stops.
        config.unlink(missing_ok=True)


def diagnostics(host_path: Path, state: Path):
    """Whitelist only; no raw host profile, process argv, paths or log contents."""
    from . import __version__

    host = host_from(host_path)
    result = {
        "schema_version": 1,
        "version": __version__,
        "checked_utc": bundle.now(),
        "transport": host.transport,
        "platform": host.platform,
        "network_check_performed": False,
        "client_verified_now": False,
        "jobs": [],
    }
    if host.transport == "local":
        live = lab.status(state)
        result["process"] = {k: live[k] for k in ("stage", "running")}
    for path in sorted((state / "jobs").glob("*.json"))[-20:]:
        job = load_json(path)
        if job.get("host_sha256") not in (None, host_digest(host)):
            continue
        code = job.get("error", {}).get("code")
        if code is not None:
            from .i18n import messages

            if code not in messages("en"):
                code = "EXECUTION_FAILED"
        result["jobs"].append(
            {
                "stage": job.get("stage")
                if job.get("stage")
                in ("queued", "applying", "server_started", "failed", "rolled_back", "recovery_required")
                else "unknown",
                "error_code": code,
            }
        )
    evidence = []
    for path in (state / "verification").glob("*.json"):
        item = load_json(path)
        if item.get("host_sha256") == host_digest(host):
            stamp = dt.datetime.fromisoformat(item["checked_utc"])
            if stamp.tzinfo is not None:
                evidence.append((stamp, item))
    if evidence:
        stamp, last = max(evidence, key=lambda entry: entry[0])
        result["last_probe"] = {
            "checked_utc": stamp.isoformat(),
            "success": bool(last.get("success")),
            "age_seconds": max(0, int((dt.datetime.now(dt.timezone.utc) - stamp).total_seconds())),
            "historical_only": True,
        }
    return result


def reconcile_local(state: Path, job_id: str, *, allow_write=False):
    import re

    if not allow_write:
        raise RecoveryError("WRITE_NOT_AUTHORIZED")
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise RecoveryError("CONFIG_INVALID")
    with target_lock(state):
        path = state / "jobs" / (job_id + ".json")
        record = load_json(path)
        process_path = state / "releases" / job_id / "process.json"
        if record["stage"] == "server_started":
            return {**record, "live": lab.status(state)}
        if not process_path.exists():
            record["stage"] = "recovery_required"
        else:
            launch = load_json(process_path)
            if lab.owned_process(launch["process"]):
                lab.terminate(launch["process"])
            # Repair an interrupted current pointer only if it belongs to this job.
            current = state / "current.json"
            if current.exists() and load_json(current).get("job_id") == job_id:
                current.unlink()
            record["stage"] = "rolled_back"
        atomic_write(path, canonical(record), overwrite=True)
        return record
