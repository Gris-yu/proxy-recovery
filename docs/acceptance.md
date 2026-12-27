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

## Unreleased P0 follow-up

[Windows/Linux Python 3.11–3.13 checks](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336125)
passed after adding private-DACL, expiry, offline rotation/wizard/diagnostics,
interrupted-job and failure-cleanup tests.

The [disposable Ubuntu VM drill](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336102)
also passed both real-engine loopback recovery protocols and a real systemd
service lifecycle: dynamic non-root UID, config credentials, TLS-verified HTTPS,
killed detached apply job, rollback callback and exact-unit uninstall retaining
recovery input. Route discovery requires AF_NETLINK alongside internet/Unix
sockets; capabilities remain empty.

Linux test archive SHA256:
`7c103cb2f9a7dc54cb82962043596718ed27989a478d6405f0939a9b775f889f`

Extracted Linux engine SHA256:
`ab92d1b3f0b72a84e42aa4ab4d081bbac8e07740de5ac65ecedabb1112a73772`

The callback is manually triggered in CI. No natural timer-delay, public SSH
disconnect, cloud routing, Debian or mobile acceptance is claimed. These changes
remain untagged; there is no new release for incremental P0 work.
