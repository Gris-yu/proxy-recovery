"""Small release-content gate; not a substitute for secret scanning/review."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_SUFFIXES = {".key", ".pem", ".prb", ".exe", ".dll", ".db", ".sqlite", ".log"}


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
    findings = []
    for raw in tracked:
        if not raw:
            continue
        relative = raw.decode("utf-8")
        path = ROOT / relative
        if path.suffix.lower() in FORBIDDEN_SUFFIXES or any(
            part in {"private", "backups", ".venv", "lab-state"} or part.startswith("pytest-of-")
            for part in path.relative_to(ROOT).parts
        ):
            findings.append(relative)
            continue
        if path.stat().st_size > 1024 * 1024:
            findings.append(relative)
            continue
        data = path.read_bytes()
        if re.search(rb"(?m)^-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", data):
            findings.append(relative)
        if re.search(rb"(?:ghp_|github_pat_)[A-Za-z0-9_]{25,}", data):
            findings.append(relative)
    if findings:
        print("Release content requires review:", sorted(set(findings)))
        return 1
    print("Tracked public-tree content gate passed; independent review still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
