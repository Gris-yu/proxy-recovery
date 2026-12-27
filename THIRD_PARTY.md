# Third-party software

The repository is a new implementation. It does not copy the private project's
source files or redistribute its backups, certificates, binary bundles or logs.
Behavioral ideas include streaming backup, explicit trust, isolated validation
and separating backup integrity from whole-service recovery.

Runtime libraries: cryptography (Apache-2.0/BSD), pydantic (MIT), psutil (BSD-3-Clause),
Paramiko (LGPL-2.1). Paramiko is installed as a separate Python dependency and is
not vendored into this project's wheel or source distribution.
Optional MCP SDK (MIT). Dependency versions are recorded in development lock files;
their packages carry their respective licenses. Verify transitive notices when
redistributing dependencies rather than just installing them.

sing-box 1.12.12 is operator-provided and not included in wheel, sdist or source
archives. Consult its [license and sources](https://github.com/SagerNet/sing-box/tree/v1.12.12)
before redistributing it or recovery bundles containing it. A binary checksum
alone proves neither provenance nor licensing compliance.
