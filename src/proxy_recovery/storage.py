import hashlib
import json
import os
import tempfile
from pathlib import Path

from .errors import RecoveryError
from .permissions import restrict, safe_path


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_write(path: Path, data: bytes, *, overwrite: bool = False) -> None:
    """Private temp + atomic replace; exclusive destination creation by default."""
    path = Path(path)
    safe_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise RecoveryError("UNSAFE_PATH")
    fd, name = tempfile.mkstemp(prefix=".pr-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            restrict(Path(name))
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(name, path)
        else:
            try:
                os.link(name, path)
            except FileExistsError as exc:
                raise RecoveryError("ALREADY_EXISTS") from exc
    finally:
        Path(name).unlink(missing_ok=True)


def load_json(path: Path, limit: int = 1024 * 1024):
    if path.stat().st_size > limit:
        raise RecoveryError("SIZE_LIMIT")
    return json.loads(path.read_text(encoding="utf-8"))
