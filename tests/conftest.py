import base64
import tempfile
from pathlib import Path

import pytest

from proxy_recovery import bundle
from proxy_recovery.models import Artifact, HostProfile, Payload, ServiceSpec
from proxy_recovery.storage import atomic_write, canonical, digest


def pytest_configure(config):
    root = Path(__file__).resolve().parents[1]
    target = Path(config.option.basetemp or tempfile.gettempdir()).resolve()
    if target.is_relative_to(root):
        raise pytest.UsageError(
            "Test secrets must stay outside the source tree. Set --basetemp to a private external directory."
        )


@pytest.fixture
def recovery(tmp_path):
    spec = ServiceSpec(name="test-proxy", protocols=["hysteria2"], ports={"hysteria2": 24444})
    data = b"test artifact; never executable"
    payload = Payload(
        created_utc=bundle.now(),
        spec=spec,
        identity=bundle.new_identity(spec),
        artifacts=[
            Artifact(platform="windows-amd64", sha256=digest(data), data=base64.b64encode(data).decode())
        ],
    )
    key, sealed = tmp_path / "recovery.key", tmp_path / "snapshot.prb"
    bundle.new_key(key)
    bundle.seal(payload, key, sealed)
    host = HostProfile(name="standby", endpoint="127.0.0.1", platform="windows-amd64")
    host_path = tmp_path / "host.json"
    atomic_write(host_path, canonical(host.model_dump()))
    return payload, key, sealed, host_path
