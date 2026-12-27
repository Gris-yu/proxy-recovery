# Security policy

This is an early alpha, not a hardened production management system. The SSH
worker is experimental. Installation tasks require root, while the managed
proxy service uses a dynamic non-root UID and systemd credentials. Do not grant
the installer access to a host containing unrelated workloads.

Bundles use the cryptography library's authenticated Fernet recipe with a
generated random key. Losing the key prevents recovery; possession of it permits
decryption AND creation of trusted bundles. Keep the key outside the server and
separate from the bundle. A trusted bundle contains executable engine bytes:
only import bundles from an operator-controlled source. This is not a sandbox
for untrusted executables. Per-file digests detect corruption, not publisher identity.

Lab processes and exported client files contain plaintext secrets. POSIX modes
are restricted. New private Windows files receive a protected explicit DACL for
the current owner, SYSTEM and Administrators before secret bytes are written;
chmod alone is not treated as protection. Keep the workspace private. Private temporary
directories must be on a trusted filesystem. No cloud upload occurs automatically.

If A is compromised, do not reuse its identity on B. This alpha does not provide
automated credential rotation. Generate a new bundle and replace client profiles.
Quota accounting and concurrent A/B consistency are not supported.

Report vulnerabilities through GitHub private vulnerability reporting if enabled.
If it is not available, open a minimal issue requesting a private contact without
exploit details or secrets. Do not attach live bundles or private keys.
