import socket
import ssl
from urllib.parse import urlsplit

from .errors import RecoveryError


def https_through_proxy(proxy_port: int, url: str, *, ca_file: str | None = None, timeout: int = 12):
    """Verify TLS and an HTTP response through a local HTTP CONNECT proxy."""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise RecoveryError("CONFIG_INVALID")
    host, port = parsed.hostname, parsed.port or 443
    if any(c in url for c in "\r\n"):
        raise RecoveryError("CONFIG_INVALID")
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    try:
        with socket.create_connection(("127.0.0.1", proxy_port), timeout=timeout) as conn:
            conn.settimeout(timeout)
            conn.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("ascii"))
            header = b""
            while not header.endswith(b"\r\n\r\n") and len(header) < 8192:
                byte = conn.recv(1)
                if not byte:
                    break
                header += byte
            if not header.startswith(b"HTTP/1.1 200") and not header.startswith(b"HTTP/1.0 200"):
                raise RecoveryError("PROBE_FAILED", True)
            context = ssl.create_default_context(cafile=ca_file)
            with context.wrap_socket(conn, server_hostname=host) as secured:
                secured.sendall(
                    f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nConnection: close\r\n\r\n".encode("ascii")
                )
                response = b""
                while b"\r\n" not in response and len(response) < 8192:
                    part = secured.recv(1024)
                    if not part:
                        break
                    response += part
                status = int(response.split(b" ", 2)[1])
                if not 200 <= status < 400:
                    raise RecoveryError("PROBE_FAILED", True)
                return {"https_status": status, "tls_verified": True}
    except (OSError, ValueError, IndexError, UnicodeError) as exc:
        raise RecoveryError("PROBE_FAILED", True) from exc
