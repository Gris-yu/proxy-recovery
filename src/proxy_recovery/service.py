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
    state.mkdir(parents=True, exist_ok=True)
    with (state / "operation.lock").open("a+b") as stream:
        stream.seek(0)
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
):
    payload, host = bundle.open_bundle(bundle_path, key), host_from(host_path)
    local = host.model_copy(update={"platform": lab.platform_name()})
    # Client runs on the controller; its binary must also be available in the bundle.
    directory.mkdir(parents=True, exist_ok=False)
    os.chmod(directory, 0o700)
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
    lab.check_engine(binary, config)
    process = lab.spawn(binary, config)
    try:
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
        lab.terminate(process)
