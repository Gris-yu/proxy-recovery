"""Authenticated encrypted portable payload; never extract arbitrary archives."""

import base64
import datetime as dt
import secrets
import uuid
from pathlib import Path

from cryptography import x509
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, x25519
from cryptography.x509.oid import NameOID

from .errors import RecoveryError
from .models import Artifact, Identity, Payload, ServiceSpec
from .storage import atomic_write, canonical, digest

MAX_BUNDLE = 160 * 1024 * 1024
MAX_BINARY = 48 * 1024 * 1024
MAGIC = b"PROXY-RECOVERY-1\n"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def new_key(path: Path):
    atomic_write(path, Fernet.generate_key() + b"\n")


def cipher(key_file: Path) -> Fernet:
    try:
        if key_file.stat().st_size > 128:
            raise ValueError("key too large")
        return Fernet(key_file.read_bytes().strip())
    except (ValueError, OSError) as exc:
        raise RecoveryError("KEY_INVALID") from exc


def new_identity(spec: ServiceSpec, *, days: int = 365) -> Identity:
    if type(days) is not int or not 1 <= days <= 397:
        raise RecoveryError("CONFIG_INVALID")
    raw = x25519.X25519PrivateKey.generate()
    priv = raw.private_bytes_raw()
    pub = raw.public_key().public_bytes_raw()
    tls_key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, spec.server_name)])
    clock = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(tls_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(clock - dt.timedelta(minutes=5))
        .not_valid_after(clock + dt.timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(spec.server_name)]), critical=False)
        .sign(tls_key, hashes.SHA256())
    )

    def enc(b):
        return base64.urlsafe_b64encode(b).decode().rstrip("=")

    return Identity(
        uuid=str(uuid.uuid4()),
        password=secrets.token_urlsafe(32),
        reality_private=enc(priv),
        reality_public=enc(pub),
        short_id=secrets.token_hex(8),
        certificate=cert.public_bytes(serialization.Encoding.PEM).decode(),
        tls_private=tls_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode(),
    )


def artifact(path: Path, platform: str, expected_sha256: str) -> Artifact:
    if path.stat().st_size > MAX_BINARY:
        raise RecoveryError("SIZE_LIMIT")
    data = path.read_bytes()
    if digest(data) != expected_sha256:
        raise RecoveryError("ARTIFACT_MISMATCH")
    return Artifact(platform=platform, sha256=expected_sha256, data=base64.b64encode(data).decode())


def validate_payload(payload: Payload, *, allow_expired=False) -> Payload:
    for entry in payload.artifacts:
        try:
            raw = base64.b64decode(entry.data, validate=True)
        except ValueError as exc:
            raise RecoveryError("BUNDLE_INVALID") from exc
        if len(raw) > MAX_BINARY or digest(raw) != entry.sha256:
            raise RecoveryError("ARTIFACT_MISMATCH")
    try:
        cert = x509.load_pem_x509_certificate(payload.identity.certificate.encode())
        private = serialization.load_pem_private_key(payload.identity.tls_private.encode(), password=None)
        if cert.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        ) != private.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        ):
            raise ValueError("key mismatch")
        if not allow_expired and dt.datetime.now(dt.timezone.utc) >= cert.not_valid_after_utc:
            raise RecoveryError("CERT_EXPIRED")
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if payload.spec.server_name not in names.get_values_for_type(x509.DNSName):
            raise ValueError("certificate name mismatch")
        uuid.UUID(payload.identity.uuid)
        raw = base64.urlsafe_b64decode(payload.identity.reality_private + "=")
        derived = x25519.X25519PrivateKey.from_private_bytes(raw).public_key().public_bytes_raw()
        if base64.urlsafe_b64encode(derived).decode().rstrip("=") != payload.identity.reality_public:
            raise ValueError("reality identity mismatch")
        if not payload.identity.password or len(payload.identity.short_id) != 16:
            raise ValueError("invalid identity")
    except (ValueError, TypeError, x509.ExtensionNotFound) as exc:
        raise RecoveryError("BUNDLE_INVALID") from exc
    return payload


def seal(payload: Payload, key_file: Path, output: Path):
    validate_payload(payload)
    token = MAGIC + cipher(key_file).encrypt(canonical(payload.model_dump()))
    if len(token) > MAX_BUNDLE:
        raise RecoveryError("SIZE_LIMIT")
    atomic_write(output, token)


def open_bundle(path: Path, key_file: Path, *, allow_expired=False) -> Payload:
    if path.stat().st_size > MAX_BUNDLE:
        raise RecoveryError("SIZE_LIMIT")
    raw = path.read_bytes()
    if not raw.startswith(MAGIC):
        raise RecoveryError("BUNDLE_INVALID")
    try:
        value = cipher(key_file).decrypt(raw[len(MAGIC) :])
        payload = Payload.model_validate_json(value)
    except (InvalidToken, ValueError) as exc:
        raise RecoveryError("BUNDLE_INVALID") from exc
    return validate_payload(payload, allow_expired=allow_expired)


def rotate(path: Path, key: Path, output: Path, *, mode: str, days: int = 365):
    payload = open_bundle(path, key, allow_expired=True)
    fresh = new_identity(payload.spec, days=days)
    if mode == "certificate":
        fresh = payload.identity.model_copy(
            update={"certificate": fresh.certificate, "tls_private": fresh.tls_private}
        )
    elif mode != "identity":
        raise RecoveryError("CONFIG_INVALID")
    updated = payload.model_copy(update={"identity": fresh, "created_utc": now()})
    seal(updated, key, output)
    return {
        "stage": "bundle_rotated",
        "mode": mode,
        "client_reexport_required": True,
        "deployed": False,
        **summary(updated),
    }


def summary(payload: Payload):
    stamp = dt.datetime.fromisoformat(payload.created_utc)
    if stamp.tzinfo is None:
        raise RecoveryError("BUNDLE_INVALID")
    return {
        "service": payload.spec.name,
        "created_utc": payload.created_utc,
        "age_seconds": max(0, int((dt.datetime.now(dt.timezone.utc) - stamp).total_seconds())),
        "engine_version": payload.spec.engine_version,
        "protocols": payload.spec.protocols,
        "platforms": [a.platform for a in payload.artifacts],
        "quota_supported": False,
        "certificate_expires_utc": x509.load_pem_x509_certificate(
            payload.identity.certificate.encode()
        ).not_valid_after_utc.isoformat(),
    }
