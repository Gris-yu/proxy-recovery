import base64
import ipaddress
import json
import os
import shlex
import socket
import struct
import subprocess
from pathlib import Path

import paramiko

from .errors import RecoveryError
from .models import HostProfile, Payload, Plan
from .render import server_config
from .storage import atomic_write, canonical


def verify_bind(host: HostProfile):
    """Fail closed on Windows: source address must belong to a physical adapter."""
    if not host.bind_address or ipaddress.ip_address(host.bind_address).is_loopback:
        raise RecoveryError("INDEPENDENT_ROUTE_REQUIRED")
    if os.name == "nt":
        script = (
            "@(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | "
            "Get-NetIPAddress -AddressFamily IPv4 | Select-Object IPAddress,InterfaceIndex) | "
            "ConvertTo-Json -Compress"
        )
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                timeout=20,
                check=True,
            )
            addresses = json.loads(result.stdout.decode("utf-8-sig"))
            addresses = [addresses] if isinstance(addresses, dict) else addresses
            matches = [item for item in addresses if item["IPAddress"] == host.bind_address]
            if len(matches) != 1:
                raise RecoveryError("INDEPENDENT_ROUTE_REQUIRED")
            return int(matches[0]["InterfaceIndex"])
        except (subprocess.SubprocessError, ValueError, TypeError) as exc:
            raise RecoveryError("INDEPENDENT_ROUTE_REQUIRED") from exc
    else:
        # Source binding is not proof of bypassing a TUN route on Linux/macOS.
        raise RecoveryError("PLATFORM_UNSUPPORTED")


def invoke(host: HostProfile, request: dict):
    index = verify_bind(host)
    try:
        ipaddress.IPv4Address(host.ssh_host)
    except ValueError as exc:
        raise RecoveryError("CONFIG_INVALID") from exc
    known = Path(host.known_hosts).resolve()
    if not known.is_file():
        raise RecoveryError("HOST_TRUST_REQUIRED")
    worker = Path(__file__).with_name("remote_worker.py").read_bytes()
    # Bootstrap only writes a temporary stdlib worker; input is JSON, never shell text.
    bootstrap = (
        "import base64,os,tempfile,runpy;os.umask(0o077);"
        "f=tempfile.NamedTemporaryFile(suffix='.py',delete=False);"
        f"f.write(base64.b64decode('{base64.b64encode(worker).decode()}'));"
        "f.close();\ntry: runpy.run_path(f.name,run_name='__main__')\nfinally: os.unlink(f.name)"
    )
    command = "python3 -c " + shlex.quote(bootstrap)
    # Bind interface AND source IP. Binding just the source address is not proof
    # of bypassing a VPN's default route on Windows.
    connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client = paramiko.SSHClient()
    try:
        connection.settimeout(20)
        connection.setsockopt(socket.IPPROTO_IP, 31, struct.pack("!I", index))
        connection.bind((host.bind_address, 0))
        connection.connect((host.ssh_host, host.ssh_port))
        client.load_host_keys(str(known))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(
            host.ssh_host,
            port=host.ssh_port,
            username=host.ssh_user,
            key_filename=host.identity_file,
            allow_agent=not bool(host.identity_file),
            look_for_keys=False,
            sock=connection,
            timeout=20,
            banner_timeout=20,
            auth_timeout=20,
        )
        client.get_transport().set_keepalive(15)
        stdin, stdout, stderr = client.exec_command(command, timeout=300)
        stdin.write(canonical(request))
        stdin.flush()
        stdin.channel.shutdown_write()
        raw = stdout.read(160 * 1024 * 1024 + 1)
        if len(raw) > 160 * 1024 * 1024:
            raise RecoveryError("SIZE_LIMIT")
        try:
            response = json.loads(raw)
        except ValueError as exc:
            raise RecoveryError("SSH_FAILED", True) from exc
        if not response.get("ok"):
            raise RecoveryError(response.get("error", {}).get("code", "REMOTE_EXECUTION_FAILED"))
        if stdout.channel.recv_exit_status():
            raise RecoveryError("SSH_FAILED", True)
        return response["result"]
    except (OSError, paramiko.SSHException) as exc:
        raise RecoveryError("SSH_FAILED", True) from exc
    finally:
        client.close()
        connection.close()


def doctor(host: HostProfile, ports):
    return invoke(host, {"action": "doctor", "ports": ports})


def apply_remote(payload: Payload, host: HostProfile, plan: Plan, state: Path):
    from .service import target_lock

    with target_lock(state):
        selected = next((a for a in payload.artifacts if a.platform == "linux-amd64"), None)
        if not selected:
            raise RecoveryError("ARTIFACT_MISSING")
        # Query even without a receipt: the previous SSH response may have been lost.
        receipt = state / "jobs" / (plan.plan_id + ".json")
        try:
            existing = invoke(host, {"action": "status", "job_id": plan.plan_id})
        except RecoveryError as exc:
            if exc.code != "JOB_NOT_FOUND":
                raise
        else:
            atomic_write(receipt, canonical(existing), overwrite=True)
            return existing
        result = invoke(
            host,
            {
                "action": "submit",
                "job_id": plan.plan_id,
                "ports": plan.ports,
                "config": server_config(payload, host),
                "payload": payload.model_dump(),
            },
        )
        atomic_write(receipt, canonical(result))
        return result
