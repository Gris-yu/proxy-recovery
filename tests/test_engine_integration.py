"""Real sing-box over loopback. Opt in with PROXY_RECOVERY_TEST_ENGINE.

No production endpoints. A and B are separate processes/directories/ports on
one machine; this is not a Linux VM, cloud firewall or mobile-client test.
"""

import datetime as dt
import ipaddress
import os
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from proxy_recovery import bundle, lab, service
from proxy_recovery.models import HostProfile, Payload, ServiceSpec
from proxy_recovery.storage import atomic_write, canonical, digest

ENGINE = os.environ.get("PROXY_RECOVERY_TEST_ENGINE")
pytestmark = pytest.mark.skipif(not ENGINE, reason="explicit real engine path required")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        data = b"proxy-recovery-isolated-test"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def https_fixture(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.DNSName("localhost"), x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]
            ),
            False,
        )
        .sign(key, hashes.SHA256())
    )
    ca, private = tmp_path / "fixture.crt", tmp_path / "fixture.key"
    ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(ca, private)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    # Reality handshake is fixed to port 443 in the current typed spec.
    reality = None
    try:
        reality = ThreadingHTTPServer(("127.0.0.1", 443), Handler)
        reality.socket = context.wrap_socket(reality.socket, server_side=True)
        threading.Thread(target=reality.serve_forever, daemon=True).start()
    except OSError:
        pass
    yield f"https://127.0.0.1:{server.server_port}/", str(ca), reality is not None
    server.shutdown()
    server.server_close()
    if reality:
        reality.shutdown()
        reality.server_close()


@pytest.mark.parametrize("protocol", ["hysteria2", "vless"])
def test_a_down_b_recovers_with_real_client(tmp_path, https_fixture, protocol):
    url, ca, reality_available = https_fixture
    if protocol == "vless" and not reality_available:
        pytest.skip("isolated Reality handshake port 443 occupied")
    a_state, b_state = tmp_path / "a-state", tmp_path / "b-state"
    platform = lab.platform_name()
    key, original, backed_up = tmp_path / "recovery.key", tmp_path / "initial.prb", tmp_path / "backup.prb"
    bundle.new_key(key)
    a_port, b_port = service.free_port(), service.free_port()
    spec = ServiceSpec(
        name="isolated", protocols=[protocol], ports={protocol: a_port}, reality_handshake="localhost"
    )
    binary = Path(ENGINE)
    payload = Payload(
        created_utc=bundle.now(),
        spec=spec,
        identity=bundle.new_identity(spec),
        artifacts=[bundle.artifact(binary, platform, digest(binary.read_bytes()))],
    )
    bundle.seal(payload, key, original)
    a = HostProfile(name="a", endpoint="127.0.0.1", platform=platform)
    b = HostProfile(name="b", endpoint="127.0.0.1", platform=platform, ports={protocol: b_port})
    a_file, b_file = tmp_path / "a.json", tmp_path / "b.json"
    atomic_write(a_file, canonical(a.model_dump()))
    atomic_write(b_file, canonical(b.model_dump()))
    try:
        a_plan = tmp_path / "a-plan.json"
        service.plan_recovery(original, key, a_file, a_plan)
        service.apply_plan(a_plan, original, key, a_file, a_state, allow_write=True)
        assert (
            service.verify_client(original, key, a_file, tmp_path / "a-probe", protocol, url, ca_file=ca)[
                "https_status"
            ]
            == 200
        )
        # Back up the actual managed release, preserving its service identity.
        bundle.seal(lab.backup_payload(a_state), key, backed_up)
        lab.stop(a_state)
        assert not lab.status(a_state)["running"]
        if protocol == "vless":
            with socket.socket() as test:
                assert test.connect_ex(("127.0.0.1", a_port)) != 0
        # Recover using only external backup, copied key, and B profile.
        controller = tmp_path / "第二台控制电脑"
        controller.mkdir()
        new_key = controller / "offline.key"
        new_key.write_bytes(key.read_bytes())
        b_plan = controller / "b-plan.json"
        service.plan_recovery(backed_up, new_key, b_file, b_plan)
        result = service.apply_plan(b_plan, backed_up, new_key, b_file, b_state, allow_write=True)
        assert result["stage"] == "server_started"
        assert not result["client_verified"]
        verified = service.verify_client(
            backed_up, new_key, b_file, controller / "probe", protocol, url, ca_file=ca, state=b_state
        )
        assert {k: verified[k] for k in ("protocol", "stage", "https_status", "tls_verified")} == {
            "protocol": protocol,
            "stage": "client_verified",
            "https_status": 200,
            "tls_verified": True,
        }
        assert verified["historical_only"] is True
        assert service.diagnostics(b_file, b_state)["last_probe"]["success"]
        assert not (controller / "probe" / "client.json").exists()
        assert not lab.status(a_state)["running"]
        # Model a controller loss between engine launch and receipt commit.
        receipt = b_state / "jobs" / (result["job_id"] + ".json")
        interrupted = __import__("json").loads(receipt.read_text())
        interrupted["stage"] = "applying"
        receipt.write_bytes(canonical(interrupted))
        assert service.reconcile_local(b_state, result["job_id"], allow_write=True)["stage"] == "rolled_back"
        assert not (b_state / "current.json").exists()
    finally:
        if (a_state / "current.json").exists():
            lab.stop(a_state)
        if (b_state / "current.json").exists():
            lab.stop(b_state)
