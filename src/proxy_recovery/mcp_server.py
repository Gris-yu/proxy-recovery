"""Workspace-constrained tools. Secret contents are never tool results."""

import re
import uuid
from pathlib import Path

from . import bundle, lab, service
from .errors import RecoveryError
from .storage import load_json


def scoped(root: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise RecoveryError("UNSAFE_PATH")
    path = (root / candidate).resolve()
    if not path.is_relative_to(root.resolve()):
        raise RecoveryError("UNSAFE_PATH")
    return path


def build_server(workspace: Path, allow_hosts: list[str]):
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("proxy-recovery")
    root = workspace.resolve()
    grants = {name: service.host_digest(service.host_from(scoped(root, name))) for name in allow_hosts}

    def guard(call):
        try:
            return {"ok": True, "result": call()}
        except Exception as exc:
            return {
                "ok": False,
                "error": {"code": exc.code if isinstance(exc, RecoveryError) else "CONFIG_INVALID"},
            }

    def paths(bundle_name, host_name):
        return scoped(root, bundle_name), root / "recovery.key", scoped(root, host_name)

    @server.tool(structured_output=True)
    def verify_backup(bundle_name: str) -> dict[str, object]:
        """Authenticate a bundle and return non-secret metadata."""
        return guard(
            lambda: bundle.summary(bundle.open_bundle(scoped(root, bundle_name), root / "recovery.key"))
        )

    @server.tool(structured_output=True)
    def create_recovery_plan(bundle_name: str, host_name: str) -> dict[str, object]:
        """Create a plan, without contacting or changing a server."""

        def run():
            b, key, h = paths(bundle_name, host_name)
            output = scoped(root, "plans/" + uuid.uuid4().hex + ".json")
            result = service.plan_recovery(b, key, h, output)
            return {"plan_file": output.relative_to(root).as_posix(), **result}

        return guard(run)

    @server.tool(structured_output=True)
    def apply_plan(plan_file: str, bundle_name: str, host_name: str) -> dict[str, object]:
        """Apply a plan only to a host pre-authorized at MCP server startup."""

        def run():
            b, key, h = paths(bundle_name, host_name)
            host = service.host_from(h)
            # Bind grant to the immutable profile path, not a user-editable display name.
            if grants.get(host_name) != service.host_digest(host):
                raise RecoveryError("WRITE_NOT_AUTHORIZED")
            return service.apply_plan(
                scoped(root, plan_file), b, key, h, scoped(root, "state/" + host.name), allow_write=True
            )

        return guard(run)

    @server.tool(structured_output=True)
    def get_status(host_name: str) -> dict[str, object]:
        """Read a loopback lab status. Remote jobs use get_job."""

        def run():
            host = service.host_from(scoped(root, host_name))
            if host.transport != "local":
                raise RecoveryError("CONFIG_INVALID")
            return lab.status(scoped(root, "state/" + host.name))

        return guard(run)

    @server.tool(structured_output=True)
    def get_job(host_name: str, job_id: str) -> dict[str, object]:
        """Query a job, including after an SSH timeout; no write is retried."""

        def run():
            if not re.fullmatch(r"[a-f0-9]{32}", job_id):
                raise RecoveryError("CONFIG_INVALID")
            host = service.host_from(scoped(root, host_name))
            if host.transport == "local":
                return load_json(scoped(root, f"state/{host.name}/jobs/{job_id}.json"))
            from .remote import invoke

            return invoke(host, {"action": "status", "job_id": job_id})

        return guard(run)

    @server.tool(structured_output=True)
    def validate_config(spec_name: str) -> dict[str, object]:
        """Validate a logical configuration offline; no server access."""

        def run():
            from .models import ServiceSpec

            spec = ServiceSpec.model_validate(load_json(scoped(root, spec_name)))
            return {"valid": True, "protocols": spec.protocols, "engine_version": spec.engine_version}

        return guard(run)

    @server.tool(structured_output=True)
    def export_diagnostics(host_name: str) -> dict[str, object]:
        """Return whitelisted local diagnostics, without keys, IPs, logs or network access."""

        def run():
            h = scoped(root, host_name)
            host = service.host_from(h)
            return service.diagnostics(h, scoped(root, "state/" + host.name))

        return guard(run)

    return server


def serve(workspace: Path, allow_hosts: list[str]):
    build_server(workspace, allow_hosts).run(transport="stdio")
