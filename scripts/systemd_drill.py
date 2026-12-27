"""Actual systemd lifecycle drill; ONLY on a fresh GitHub-hosted disposable VM.

Never use this script on a production or developer host. Service binds loopback.
No firewall, DNS, SSH or package configuration is changed. Test secrets stay in
the VM; only a non-secret result summary is printed.
"""

import argparse
import json
import os
import ssl
import subprocess
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from proxy_recovery import bundle, service
from proxy_recovery import remote_worker as worker
from proxy_recovery.models import HostProfile, Payload, ServiceSpec
from proxy_recovery.render import server_config
from proxy_recovery.storage import atomic_write, canonical, digest


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


def wait_for(check, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise RuntimeError("drill stage timed out")


def read_status(job_id):
    path = worker.ROOT / "jobs" / job_id / "status.json"
    return json.loads(path.read_text()) if path.exists() else {}


def main(engine: Path):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("only GitHub-hosted disposable runners are allowed")
    if os.geteuid() != 0 or worker.ROOT.exists() or worker.UNIT.exists():
        raise RuntimeError("root and clean tool-owned paths required")
    result = {"systemd_vm": True, "loopback_only": True, "public_vps_tested": False}
    jobs = []
    with tempfile.TemporaryDirectory(prefix="proxy-recovery-drill-") as temp:
        root = Path(temp)
        port = service.free_port()
        spec = ServiceSpec(
            name="ci-drill", protocols=["hysteria2"], ports={"hysteria2": port}, server_name="localhost"
        )
        identity = bundle.new_identity(spec)
        payload = Payload(
            created_utc=bundle.now(),
            spec=spec,
            identity=identity,
            artifacts=[bundle.artifact(engine, "linux-amd64", digest(engine.read_bytes()))],
        )
        host = HostProfile(name="ci", endpoint="127.0.0.1", platform="linux-amd64")
        key, sealed, host_file = root / "key", root / "bundle.prb", root / "host.json"
        bundle.new_key(key)
        bundle.seal(payload, key, sealed)
        atomic_write(host_file, canonical(host.model_dump()))
        cert, private = root / "fixture.crt", root / "fixture.key"
        atomic_write(cert, identity.certificate.encode())
        atomic_write(private, identity.tls_private.encode())
        https = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, private)
        https.socket = context.wrap_socket(https.socket, server_side=True)
        threading.Thread(target=https.serve_forever, daemon=True).start()
        try:
            first = uuid.uuid4().hex
            jobs.append(first)
            request = {
                "action": "submit",
                "job_id": first,
                "ports": spec.ports,
                "config": server_config(payload, host),
                "payload": payload.model_dump(),
            }
            worker.dispatch(request)
            wait_for(
                lambda: (
                    read_status(first).get("stage") in ("server_started", "rolled_back", "recovery_required")
                )
            )
            if read_status(first)["stage"] != "server_started":
                print(json.dumps({"job_status": read_status(first)}))
                diagnostic = subprocess.run(
                    [
                        "systemctl",
                        "show",
                        "proxy-recovery.service",
                        "-p",
                        "Result",
                        "-p",
                        "ExecMainCode",
                        "-p",
                        "ExecMainStatus",
                        "-p",
                        "LoadState",
                        "-p",
                        "LoadError",
                    ],
                    capture_output=True,
                    text=True,
                )
                print(diagnostic.stdout)
                journal = subprocess.run(
                    ["journalctl", "-u", "proxy-recovery.service", "-n", "40", "-o", "json"],
                    capture_output=True,
                    text=True,
                )
                categories = set()
                for line in journal.stdout.splitlines():
                    try:
                        message = json.loads(line).get("MESSAGE", "")
                        if isinstance(message, list):
                            if all(isinstance(item, int) for item in message):
                                message = bytes(message).decode("utf-8", errors="replace")
                            else:
                                message = " ".join(str(item) for item in message)
                        message = str(message).lower()
                    except ValueError:
                        continue
                    for term in (
                        "netlink",
                        "permission denied",
                        "operation not permitted",
                        "address family",
                        "no such file",
                        "credentials",
                        "namespace",
                        "bad unit",
                        "executable",
                    ):
                        if term in message:
                            categories.add(term)
                print(json.dumps({"service_failure_categories": sorted(categories)}))
                # Unit syntax contains only owned test paths, not config contents.
                expected = worker.ROOT / "jobs" / first / "expected-unit.txt"
                if expected.exists():
                    unit_copy = root / "proxy-recovery.service"
                    unit_copy.write_text(expected.read_text())
                    checked = subprocess.run(
                        ["systemd-analyze", "verify", str(unit_copy)], capture_output=True, text=True
                    )
                    print(checked.stderr[:6000])
                raise RuntimeError("disposable systemd start failed")
            pid = int(
                worker.run(
                    ["systemctl", "show", "-p", "MainPID", "--value", "proxy-recovery.service"]
                ).strip()
            )
            uids = next(
                line
                for line in Path(f"/proc/{pid}/status").read_text().splitlines()
                if line.startswith("Uid:")
            )
            assert all(int(item) != 0 for item in uids.split()[1:])
            assert (
                worker.run(
                    ["systemctl", "show", "-p", "DynamicUser", "--value", "proxy-recovery.service"]
                ).strip()
                == "yes"
            )
            probe = service.verify_client(
                sealed,
                key,
                host_file,
                root / "probe",
                "hysteria2",
                f"https://localhost:{https.server_port}/",
                ca_file=str(cert),
            )
            assert probe["https_status"] == 200
            result.update(dynamic_user=True, systemd_credentials=True, https_client_verified=True)
            worker.dispatch({"action": "uninstall", "job_id": first, "allow_write": True})
            assert not worker.UNIT.exists() and not (worker.ROOT / "current.json").exists()
            assert (worker.ROOT / "releases" / first / "payload.json").exists()
            result["uninstall_retains_recovery_input"] = True
            # Kill the detached apply task AFTER its unit exists but before its
            # final commit. Fire the independently armed callback manually so
            # this drill doesn't pretend to have measured the 180s timer delay.
            second = uuid.uuid4().hex
            jobs.append(second)
            worker.dispatch({**request, "job_id": second})
            wait_for(lambda: worker.UNIT.exists(), timeout=45)
            assert read_status(second)["stage"] == "applying"
            subprocess.run(
                ["systemctl", "kill", "--signal=SIGKILL", f"proxy-recovery-job-{second}.service"],
                check=True,
                capture_output=True,
            )
            worker.run(["systemctl", "start", f"proxy-recovery-rollback-{second}.service"])
            wait_for(lambda: read_status(second).get("stage") in ("rolled_back", "recovery_required"))
            assert read_status(second)["stage"] == "rolled_back"
            assert not worker.UNIT.exists() and not (worker.ROOT / "current.json").exists()
            result.update(
                detached_apply_killed=True, rollback_callback_verified=True, timer_delay_measured=False
            )
        finally:
            for job_id in jobs:
                subprocess.run(
                    [
                        "systemctl",
                        "stop",
                        f"proxy-recovery-job-{job_id}.service",
                        f"proxy-recovery-rollback-{job_id}.timer",
                    ],
                    capture_output=True,
                )
            subprocess.run(["systemctl", "stop", "proxy-recovery.service"], capture_output=True)
            https.shutdown()
            https.server_close()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    main(parser.parse_args().engine)
