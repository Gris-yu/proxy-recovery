import datetime as dt
import ipaddress
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def aware_time(value: str):
    stamp = dt.datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("timezone required")
    return value


class ServiceSpec(StrictModel):
    schema_version: Literal[1] = 1
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    engine_version: Literal["1.12.12"] = "1.12.12"
    protocols: list[Literal["vless", "hysteria2"]] = Field(min_length=1, max_length=2)
    ports: dict[str, int]
    server_name: str = "recovery.invalid"
    reality_handshake: str = "www.example.com"

    @field_validator("server_name", "reality_handshake")
    @classmethod
    def domain(cls, value):
        if not re.fullmatch(r"(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?", value):
            raise ValueError("invalid DNS name")
        return value

    @model_validator(mode="after")
    def valid_ports(self):
        if len(set(self.protocols)) != len(self.protocols) or set(self.ports) != set(self.protocols):
            raise ValueError("one port per selected protocol required")
        if any(type(v) is not int or not 1024 <= v <= 65535 for v in self.ports.values()):
            raise ValueError("use unprivileged ports 1024..65535")
        if len(set(self.ports.values())) != len(self.ports):
            raise ValueError("ports must be distinct")
        return self


class HostProfile(StrictModel):
    schema_version: Literal[1] = 1
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{0,31}$")
    transport: Literal["local", "ssh"] = "local"
    endpoint: str
    ports: dict[str, int] = Field(default_factory=dict)
    platform: Literal["windows-amd64", "linux-amd64"] = "linux-amd64"
    ssh_host: str | None = None
    ssh_port: int = Field(default=22, ge=1, le=65535)
    ssh_user: Literal["root"] = "root"
    identity_file: str | None = None
    known_hosts: str | None = None
    bind_address: str | None = None

    @field_validator("endpoint", "ssh_host")
    @classmethod
    def hostname(cls, value):
        if value is not None:
            try:
                ipaddress.IPv4Address(value)
            except ValueError:
                if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?", value):
                    raise ValueError("invalid host")
        return value

    @field_validator("bind_address")
    @classmethod
    def ip(cls, value):
        if value:
            ipaddress.IPv4Address(value)
        return value

    @model_validator(mode="after")
    def safe_target(self):
        if self.transport == "local" and self.endpoint != "127.0.0.1":
            raise ValueError("local lab must use IPv4 loopback")
        if self.transport == "ssh" and not all([self.ssh_host, self.known_hosts, self.bind_address]):
            raise ValueError("SSH requires host, known_hosts and independent bind_address")
        if self.transport == "ssh" and self.platform != "linux-amd64":
            raise ValueError("SSH worker supports Linux amd64 only")
        if any(k not in ("vless", "hysteria2") or not 1024 <= v <= 65535 for k, v in self.ports.items()):
            raise ValueError("invalid port override")
        return self


class Artifact(StrictModel):
    platform: Literal["windows-amd64", "linux-amd64"]
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    data: str


class Identity(StrictModel):
    uuid: str
    password: str
    reality_private: str
    reality_public: str
    short_id: str
    certificate: str
    tls_private: str


class Payload(StrictModel):
    schema_version: Literal[1] = 1
    created_utc: str
    spec: ServiceSpec
    identity: Identity
    artifacts: list[Artifact] = Field(min_length=1, max_length=2)

    _time = field_validator("created_utc")(aware_time)

    @model_validator(mode="after")
    def unique_platforms(self):
        if len({a.platform for a in self.artifacts}) != len(self.artifacts):
            raise ValueError("duplicate artifact platforms")
        return self


class Plan(StrictModel):
    schema_version: Literal[1] = 1
    plan_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created_utc: str
    expires_utc: str
    bundle_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    host_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    target: str
    platform: str
    service: str
    ports: dict[str, int]
    stage: Literal["planned"] = "planned"
    changes: list[str]

    _times = field_validator("created_utc", "expires_utc")(aware_time)

    @model_validator(mode="after")
    def valid_window(self):
        start, end = dt.datetime.fromisoformat(self.created_utc), dt.datetime.fromisoformat(self.expires_utc)
        if not dt.timedelta(0) < end - start <= dt.timedelta(minutes=30):
            raise ValueError("invalid plan window")
        return self
