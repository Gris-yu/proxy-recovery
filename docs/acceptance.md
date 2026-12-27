# Local acceptance record — 2026-12-27

Scope: Windows x64 / Python 3.12, official sing-box 1.12.12 Windows binary.
Only loopback processes and temporary test files were used. No production SSH
connection, configuration change, backup decryption or service restart occurred.

Accepted locally:

- Hysteria2 and VLESS/Reality separately: A forwards a verified HTTPS request;
  the managed release is backed up; A is stopped; B restores from that external
  bundle with a copied recovery key in a different controller directory; a real
  client verifies TLS and receives HTTP 200 through B while A remains stopped.
- Bundle authentication, wrong key, corruption, mismatched artifact/identity,
  config validation, plan drift/expiry, write denial, idempotent receipt lookup,
  failed-job review, exclusive output creation and controller target locking.
- CLI language-independent JSON, English/Spanish/Chinese message-key completeness,
  MCP traversal denial, grant invalidation, default write denial, and an actual
  subprocess stdio initialization/list-tools/call-tool session.
- Linux worker timer-before-apply ordering, commit, rollback, artifact rejection,
  status validation and lost-response retry behavior at a fake systemd boundary.

The worker tests stub systemd commands; they are not Linux VM tests. The local
drill does not cover cloud routing, UDP filtering, real network loss, client app
imports, mobile devices, multi-host latency or recovery SLA. No cross-VPS timing
claim is made. Consult the published CI run separately for its platform results.

Official Windows release archive SHA256:
`352c69526b76cd199539c0e02b4042d1acc109cde3a0a671a40af4e24290faa4`

Extracted test engine SHA256:
`f1e6453b62482a95c9461d2c84d8e1a95567609f739adf6a1227a9b96c578747`

The archive matched the digest returned for the asset by GitHub's official
SagerNet release API. Engine binaries and recovery secrets are not published
with this project. This record is an acceptance scope, not a stable-release claim.
