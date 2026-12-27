"""Fetch a fixed official Linux test asset and verify GitHub's asset digest.

For isolated CI only. Does not install, start, or redistribute the engine.
"""

import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "1.12.12"
NAME = f"sing-box-{VERSION}-linux-amd64.tar.gz"


def main(output: Path):
    request = urllib.request.Request(
        f"https://api.github.com/repos/SagerNet/sing-box/releases/tags/v{VERSION}",
        headers={"User-Agent": "proxy-recovery-ci"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        metadata = json.load(response)
    asset = next(item for item in metadata["assets"] if item["name"] == NAME)
    expected = asset.get("digest", "")
    if not expected.startswith("sha256:") or not asset["browser_download_url"].startswith(
        f"https://github.com/SagerNet/sing-box/releases/download/v{VERSION}/"
    ):
        raise RuntimeError("official digest or release URL missing")
    with urllib.request.urlopen(asset["browser_download_url"], timeout=60) as response:
        data = response.read(64 * 1024 * 1024 + 1)
    if len(data) > 64 * 1024 * 1024 or "sha256:" + hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("asset digest mismatch")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        member = archive.getmember(f"sing-box-{VERSION}-linux-amd64/sing-box")
        if not member.isfile() or member.size > 48 * 1024 * 1024:
            raise RuntimeError("invalid engine member")
        binary = archive.extractfile(member).read()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(binary)
    output.chmod(0o755)
    print(
        json.dumps(
            {
                "version": VERSION,
                "source_archive_sha256": expected,
                "binary_sha256": hashlib.sha256(binary).hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
