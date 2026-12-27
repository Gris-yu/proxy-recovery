import base64
import datetime as dt
import json
import socket

import pytest
from pydantic import ValidationError

from proxy_recovery import bundle, lab, service
from proxy_recovery.cli import main
from proxy_recovery.errors import RecoveryError
from proxy_recovery.i18n import messages
from proxy_recovery.models import HostProfile, ServiceSpec
from proxy_recovery.render import client_config, server_config
from proxy_recovery.storage import atomic_write, canonical, load_json


def test_portable_authenticated_roundtrip(recovery, tmp_path):
    payload, key, sealed, _ = recovery
    another_controller = tmp_path / "另一台控制电脑"
    another_controller.mkdir()
    other = another_controller / "offline.key"
    other.write_bytes(key.read_bytes())
    assert bundle.open_bundle(sealed, other) == payload
    assert payload.identity.password.encode() not in sealed.read_bytes()
    bad_key = tmp_path / "wrong.key"
    bundle.new_key(bad_key)
    with pytest.raises(RecoveryError, match="BUNDLE_INVALID"):
        bundle.open_bundle(sealed, bad_key)


def test_corrupt_bundle(recovery):
    _, key, sealed, _ = recovery
    raw = bytearray(sealed.read_bytes())
    raw[-10] ^= 1
    sealed.write_bytes(raw)
    with pytest.raises(RecoveryError, match="BUNDLE_INVALID"):
        bundle.open_bundle(sealed, key)


def test_changed_engine_rejected(recovery):
    payload, _, _, _ = recovery
    payload.artifacts[0].data = base64.b64encode(b"changed").decode()
    with pytest.raises(RecoveryError, match="ARTIFACT_MISMATCH"):
        bundle.validate_payload(payload)


def test_key_mismatch_rejected(recovery):
    payload, _, _, _ = recovery
    payload.identity.reality_public = "x" * 43
    with pytest.raises(RecoveryError, match="BUNDLE_INVALID"):
        bundle.validate_payload(payload)


def test_plan_requires_no_source_connection(recovery, tmp_path, monkeypatch):
    _, key, sealed, host = recovery
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("must not contact A"))
    result = service.plan_recovery(sealed, key, host, tmp_path / "plan.json")
    assert result["target"] == "standby"
    assert "password" not in json.dumps(result)


def test_plan_drift_and_expiry(recovery, tmp_path):
    _, key, sealed, host = recovery
    plan = tmp_path / "plan.json"
    service.plan_recovery(sealed, key, host, plan)
    value = load_json(host)
    value["ports"] = {"hysteria2": 24445}
    host.write_bytes(canonical(value))
    with pytest.raises(RecoveryError, match="PLAN_DRIFT"):
        service.validate_plan(plan, sealed, key, host)
    value = load_json(plan)
    value["created_utc"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=30)).isoformat()
    value["expires_utc"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)).isoformat()
    plan.write_bytes(canonical(value))
    with pytest.raises(RecoveryError, match="PLAN_EXPIRED"):
        service.validate_plan(plan, sealed, key, host)


def test_write_denial_and_idempotency(recovery, tmp_path, monkeypatch):
    _, key, sealed, host = recovery
    plan, state = tmp_path / "plan.json", tmp_path / "state"
    service.plan_recovery(sealed, key, host, plan)
    with pytest.raises(RecoveryError, match="WRITE_NOT_AUTHORIZED"):
        service.apply_plan(plan, sealed, key, host, state)
    count = []
    monkeypatch.setattr(lab, "deploy", lambda *args: count.append(1))
    monkeypatch.setattr(lab, "status", lambda *args: {"stage": "stopped", "running": False})
    first = service.apply_plan(plan, sealed, key, host, state, allow_write=True)
    repeated = service.apply_plan(plan, sealed, key, host, state, allow_write=True)
    assert first["job_id"] == repeated["job_id"]
    assert repeated["live"]["running"] is False
    assert count == [1]
    assert first["client_verified"] is False


def test_failure_receipt_and_no_automatic_retry(recovery, tmp_path, monkeypatch):
    _, key, sealed, host = recovery
    plan, state = tmp_path / "plan.json", tmp_path / "state"
    service.plan_recovery(sealed, key, host, plan)

    def fail(*args):
        raise RecoveryError("ENGINE_START_FAILED")

    monkeypatch.setattr(lab, "deploy", fail)
    with pytest.raises(RecoveryError, match="ENGINE_START_FAILED"):
        service.apply_plan(plan, sealed, key, host, state, allow_write=True)
    record = load_json(next((state / "jobs").glob("*.json")))
    assert record["stage"] == "failed"
    with pytest.raises(RecoveryError, match="JOB_REQUIRES_REVIEW"):
        service.apply_plan(plan, sealed, key, host, state, allow_write=True)


def test_scope_and_port_validation():
    with pytest.raises(ValidationError):
        HostProfile(name="bad", transport="local", endpoint="192.0.2.1")
    with pytest.raises(ValidationError):
        HostProfile(name="bad", transport="ssh", endpoint="192.0.2.1")
    with pytest.raises(ValidationError):
        ServiceSpec(name="bad", protocols=["vless", "hysteria2"], ports={"vless": 1234, "hysteria2": 1234})
    with pytest.raises(ValidationError):
        ServiceSpec(name="bad", protocols=["hysteria2"], ports={"hysteria2": 443}, quota=100)


def test_render_moves_endpoint_keeps_identity(recovery):
    payload, _, _, _ = recovery
    a = HostProfile(name="a", endpoint="127.0.0.1", platform="windows-amd64")
    b = HostProfile(name="b", endpoint="127.0.0.1", platform="windows-amd64", ports={"hysteria2": 24445})
    first, second = client_config(payload, a, "hysteria2"), client_config(payload, b, "hysteria2")
    assert first["outbounds"][0]["password"] == second["outbounds"][0]["password"]
    assert first["outbounds"][0]["server_port"] != second["outbounds"][0]["server_port"]
    assert server_config(payload, a)["inbounds"][0]["listen"] == "127.0.0.1"


def test_exclusive_outputs_and_lock(tmp_path):
    file = tmp_path / "key"
    atomic_write(file, b"first")
    with pytest.raises(RecoveryError, match="ALREADY_EXISTS"):
        atomic_write(file, b"second")
    assert file.read_bytes() == b"first"
    with service.target_lock(tmp_path / "state"):
        with pytest.raises(RecoveryError, match="TARGET_BUSY"):
            with service.target_lock(tmp_path / "state"):
                pass


def test_languages_and_json_contract(recovery, capsys):
    payload, key, sealed, _ = recovery
    assert set(messages("en")) == set(messages("es")) == set(messages("zh-CN"))
    assert messages("fr") == messages("en")
    results = []
    for language in ["en", "es", "zh-CN"]:
        assert (
            main(
                ["--json", "--lang", language, "bundle", "verify", "--bundle", str(sealed), "--key", str(key)]
            )
            == 0
        )
        result = capsys.readouterr()
        results.append(json.loads(result.out))
        assert payload.identity.password not in result.out
    assert results[0] == results[1]
    assert results[1] == results[2]
    assert main(["--json", "bundle", "bad"]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "CONFIG_INVALID"


def test_english_default_even_on_chinese_system(monkeypatch, capsys):
    monkeypatch.setenv("LANG", "zh_CN.UTF-8")
    monkeypatch.setenv("LC_ALL", "zh_CN.UTF-8")
    assert messages() == messages("en")
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    help_text = capsys.readouterr().out
    assert messages("en")["title"] in help_text
    assert "{en,es,zh-CN}" in help_text
    assert "不依赖" not in help_text
