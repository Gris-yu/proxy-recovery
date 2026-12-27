"""Protect application-owned files without changing unrelated parent ACLs."""

import csv
import ctypes
import io
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from .errors import RecoveryError


def safe_path(path: Path):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        if item.is_symlink() or (hasattr(item, "is_junction") and item.is_junction()):
            raise RecoveryError("UNSAFE_PATH")
        try:
            if getattr(item.lstat(), "st_file_attributes", 0) & 0x400:
                raise RecoveryError("UNSAFE_PATH")
        except FileNotFoundError:
            pass


@lru_cache(maxsize=1)
def user_sid():
    result = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, timeout=10, check=True
    )
    row = next(csv.reader(io.StringIO(result.stdout.decode("utf-8", errors="replace"))))
    sid = row[-1].strip()
    if not sid.startswith("S-1-5-"):
        raise RecoveryError("PERMISSIONS_FAILED")
    return sid


def restrict(path: Path, *, directory=False):
    safe_path(path)
    if os.name != "nt":
        os.chmod(path, 0o700 if directory else 0o600)
        return
    # Set a protected, explicit DACL. Newly-created files get this BEFORE any
    # secret bytes are written. No change is made to unrelated parent folders.
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    descriptor = ctypes.c_void_p()
    convert = adv.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    convert.restype = ctypes.c_int
    apply = adv.SetFileSecurityW
    apply.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p]
    apply.restype = ctypes.c_int
    inherit = "OICI" if directory else ""
    sddl = f"D:P(A;{inherit};FA;;;{user_sid()})(A;{inherit};FA;;;SY)(A;{inherit};FA;;;BA)"
    if not convert(sddl, 1, ctypes.byref(descriptor), None):
        raise RecoveryError("PERMISSIONS_FAILED")
    try:
        if not apply(str(path.absolute()), 0x80000004, descriptor):
            raise RecoveryError("PERMISSIONS_FAILED")
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree(descriptor)


def private_directory(path: Path, *, exist_ok=True):
    safe_path(path)
    path.mkdir(parents=True, exist_ok=exist_ok, mode=0o700)
    restrict(path, directory=True)
