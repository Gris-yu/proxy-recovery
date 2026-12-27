import datetime as dt
import json
import os

import pytest
from pydantic import ValidationError

from proxy_recovery import bundle, lab, service
from proxy_recovery.cli import main
from proxy_recovery.errors import RecoveryError
from proxy_recovery.i18n import messages
from proxy_recovery.models import Payload, Plan
from proxy_recovery.permissions import restrict, user_sid
from proxy_recovery.quota import QuotaSnapshot, recovery_decision
from proxy_recovery.storage import atomic_write, canonical, load_json
from proxy_recovery.wizard import configure


def test_wizard_is_offline_and_validated(tmp_path, monkeypatch, capsys):
    answers = iter(["my-proxy", "both", "24443", "24444", "example.invalid", "www.example.com"])
    spec = configure(messages("en"), ask=lambda _: next(answers))
    assert spec.protocols == ["vless", "hysteria2"]
    with pytest.raises(ValidationError):
        bad = iter(["bad name", "hysteria2", "443", "localhost"])
        configure(messages("en"), ask=lambda _: next(bad))
    assert main(["--json", "init", "--interactive", "--output", str(tmp_path / "no.json")]) == 2
    assert not (tmp_path / "no.json").exists()
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert main(["init", "--interactive", "--output", str(tmp_path / "spec.json")]) == 0
    assert load_json(tmp_path / "spec.json")["protocols"] == ["hysteria2"]


def test_rotation_preserves_artifacts_not_service_secrets(recovery, tmp_path):
    original, key, sealed, _ = recovery
    for mode in ("certificate", "identity"):
        output = tmp_path / (mode + ".prb")
        report = bundle.rotate(sealed, key, output, mode=mode, days=30)
        renewed = bundle.open_bundle(output, key)
        assert report["deployed"] is False and report["client_reexport_required"]
        assert renewed.artifacts == original.artifacts
        assert renewed.identity.certificate != original.identity.certificate
        assert (renewed.identity.password == original.identity.password) == (mode == "certificate")
        assert (renewed.identity.reality_private == original.identity.reality_private) == (
            mode == "certificate"
        )
    with pytest.raises(RecoveryError, match="ALREADY_EXISTS"):
        bundle.rotate(sealed, key, sealed, mode="identity")


def test_expired_certificate_can_only_be_renewed(recovery, tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization

    payload, key, sealed, _ = recovery
    old = x509.load_pem_x509_certificate(payload.identity.certificate.encode())
    private = serialization.load_pem_private_key(payload.identity.tls_private.encode(), password=None)
    now = dt.datetime.now(dt.timezone.utc)
    expired = (
        x509.CertificateBuilder()
        .subject_name(old.subject)
        .issuer_name(old.issuer)
        .public_key(private.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=10))
        .not_valid_after(now - dt.timedelta(days=1))
        .add_extension(old.extensions[0].value, False)
        .sign(private, hashes.SHA256())
    )
    payload.identity.certificate = expired.public_bytes(serialization.Encoding.PEM).decode()
    sealed.write_bytes(bundle.MAGIC + bundle.cipher(key).encrypt(canonical(payload.model_dump())))
    with pytest.raises(RecoveryError, match="CERT_EXPIRED"):
        bundle.open_bundle(sealed, key)
    bundle.rotate(sealed, key, tmp_path / "new.prb", mode="certificate")
    bundle.open_bundle(tmp_path / "new.prb", key)


def test_timezone_and_plan_window_rejected(recovery, tmp_path):
    payload, key, sealed, host = recovery
    raw = payload.model_dump()
    raw["created_utc"] = "2026-01-01T00:00:00"
    with pytest.raises(ValidationError):
        Payload.model_validate(raw)
    plan = service.plan_recovery(sealed, key, host, tmp_path / "plan.json")
    plan["expires_utc"] = "2099-01-01T00:00:00+00:00"
    with pytest.raises(ValidationError):
        Plan.model_validate(plan)


def test_failed_probe_saved_without_credentials(recovery, tmp_path, monkeypatch):
    payload, key, sealed, host = recovery

    def fail(*args, **kwargs):
        raise RecoveryError("PROBE_FAILED")

    monkeypatch.setattr(service, "_verify_client", fail)
    state = tmp_path / "state"
    with pytest.raises(RecoveryError, match="PROBE_FAILED"):
        service.verify_client(
            sealed,
            key,
            host,
            tmp_path / "probe",
            "hysteria2",
            "https://private.example/?token=DO_NOT_EXPORT",
            state=state,
        )
    evidence = load_json(next((state / "verification").glob("*.json")))
    assert evidence["success"] is False and evidence["historical_only"]
    assert "DO_NOT_EXPORT" not in json.dumps(evidence)
    report = service.diagnostics(host, state)
    assert report["last_probe"]["success"] is False
    assert report["client_verified_now"] is False and report["network_check_performed"] is False
    text = json.dumps(report)
    assert payload.identity.password not in text
    assert "127.0.0.1" not in text and str(tmp_path) not in text


def test_interrupted_job_reconcile_does_not_relaunch(recovery, tmp_path, monkeypatch):
    state, job_id = tmp_path / "state", "c" * 32
    atomic_write(state / "jobs" / (job_id + ".json"), canonical({"stage": "applying", "job_id": job_id}))
    assert service.reconcile_local(state, job_id, allow_write=True)["stage"] == "recovery_required"
    process = {"pid": 123, "binary": "test", "created": 1.0}
    atomic_write(state / "releases" / job_id / "process.json", canonical({"process": process}))
    stopped = []
    monkeypatch.setattr(lab, "owned_process", lambda record: object())
    monkeypatch.setattr(lab, "terminate", lambda record: stopped.append(record))
    assert service.reconcile_local(state, job_id, allow_write=True)["stage"] == "rolled_back"
    assert stopped == [process]


def test_probe_engine_check_failure_removes_plaintext_profile(recovery, tmp_path, monkeypatch):
    _, key, sealed, host = recovery
    monkeypatch.setattr(lab, "platform_name", lambda: "windows-amd64")

    def fail(*args, **kwargs):
        raise RecoveryError("ENGINE_CHECK_FAILED")

    monkeypatch.setattr(lab, "check_engine", fail)
    with pytest.raises(RecoveryError, match="ENGINE_CHECK_FAILED"):
        service.verify_client(sealed, key, host, tmp_path / "probe", "hysteria2", "https://example.com")
    assert not (tmp_path / "probe" / "client.json").exists()


def test_output_permissions_are_private(tmp_path):
    path = tmp_path / "private.json"
    atomic_write(path, b"private-test")
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
        return
    import ctypes

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    needed = ctypes.c_uint32()
    get = adv.GetFileSecurityW
    get.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
    ]
    get(str(path), 4, None, 0, ctypes.byref(needed))
    buffer = ctypes.create_string_buffer(needed.value)
    assert get(str(path), 4, buffer, needed, ctypes.byref(needed))
    output = ctypes.c_void_p()
    convert = adv.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    assert convert(buffer, 1, 4, ctypes.byref(output), None)
    try:
        text = ctypes.wstring_at(output)
        # Windows abbreviates the local Administrator SID as LA in SDDL.
        owner_present = user_sid() in text or (user_sid().endswith("-500") and ";;;LA)" in text)
        assert "D:P" in text and owner_present
        assert ";;;WD)" not in text and ";;;AU)" not in text and ";;;BU)" not in text
    finally:
        kernel = ctypes.WinDLL("kernel32")
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(output)
    restrict(path)


def test_quota_semantics_fail_closed_and_never_apply():
    now = dt.datetime.now(dt.timezone.utc)
    snapshot = QuotaSnapshot(
        cycle_id="cycle-1",
        cycle_start_utc=(now - dt.timedelta(days=1)).isoformat(),
        cycle_end_utc=(now + dt.timedelta(days=1)).isoformat(),
        sampled_utc=(now - dt.timedelta(hours=1)).isoformat(),
        limit_bytes=1000,
        used_bytes=400,
        clean_checkpoint=True,
    )
    assert recovery_decision(snapshot, "conservative", now=now)["remaining_bytes"] == 0
    accepted = recovery_decision(snapshot, "accept_snapshot", now=now)
    assert accepted["remaining_bytes"] == 600 and accepted["may_overgrant"]
    assert accepted["applied"] is False and accepted["enforcement_implemented"] is False
    snapshot.clean_checkpoint = False
    with pytest.raises(RecoveryError, match="QUOTA_REVIEW_REQUIRED"):
        recovery_decision(snapshot, "accept_snapshot", now=now)
    assert recovery_decision(snapshot, "reset", now=now, reset_limit=123)["remaining_bytes"] == 123
    with pytest.raises(RecoveryError, match="CONFIG_INVALID"):
        recovery_decision(snapshot, "reset", now=now)
