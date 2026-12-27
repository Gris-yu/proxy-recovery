"""Only typed, generated sing-box 1.12.12 configurations are supported."""

from .errors import RecoveryError
from .models import HostProfile, Payload


def ports_for(payload: Payload, host: HostProfile):
    if not set(host.ports).issubset(payload.spec.ports):
        raise RecoveryError("CONFIG_INVALID")
    ports = {**payload.spec.ports, **host.ports}
    if len(set(ports.values())) != len(ports):
        raise RecoveryError("CONFIG_INVALID")
    return ports


def server_config(payload: Payload, host: HostProfile):
    spec, identity = payload.spec, payload.identity
    ports = ports_for(payload, host)
    inbounds = []
    for protocol in spec.protocols:
        item = {
            "type": protocol,
            "tag": protocol,
            "listen": "127.0.0.1" if host.transport == "local" else "0.0.0.0",
            "listen_port": ports[protocol],
        }
        if protocol == "vless":
            item.update(
                users=[{"uuid": identity.uuid, "flow": "xtls-rprx-vision"}],
                tls={
                    "enabled": True,
                    "server_name": spec.reality_handshake,
                    "reality": {
                        "enabled": True,
                        "handshake": {"server": spec.reality_handshake, "server_port": 443},
                        "private_key": identity.reality_private,
                        "short_id": [identity.short_id],
                    },
                },
            )
        else:
            item.update(
                users=[{"password": identity.password}],
                tls={
                    "enabled": True,
                    "server_name": spec.server_name,
                    "certificate": identity.certificate.splitlines(),
                    "key": identity.tls_private.splitlines(),
                },
            )
        inbounds.append(item)
    return {
        "log": {"level": "error", "timestamp": True},
        "inbounds": inbounds,
        "outbounds": [{"type": "direct", "tag": "direct"}],
    }


def client_config(payload: Payload, host: HostProfile, protocol: str, local_port: int = 1080):
    if protocol not in payload.spec.protocols or not 1024 <= local_port <= 65535:
        raise RecoveryError("CONFIG_INVALID")
    identity, spec = payload.identity, payload.spec
    outbound = {
        "type": protocol,
        "tag": "proxy",
        "server": host.endpoint,
        "server_port": ports_for(payload, host)[protocol],
    }
    if protocol == "vless":
        outbound.update(
            uuid=identity.uuid,
            flow="xtls-rprx-vision",
            tls={
                "enabled": True,
                "server_name": spec.reality_handshake,
                "utls": {"enabled": True, "fingerprint": "chrome"},
                "reality": {
                    "enabled": True,
                    "public_key": identity.reality_public,
                    "short_id": identity.short_id,
                },
            },
        )
    else:
        outbound.update(
            password=identity.password,
            tls={
                "enabled": True,
                "server_name": spec.server_name,
                "certificate": identity.certificate.splitlines(),
            },
        )
    return {
        "log": {"level": "error"},
        "inbounds": [{"type": "mixed", "listen": "127.0.0.1", "listen_port": local_port}],
        "outbounds": [outbound],
        "route": {"final": "proxy"},
    }
