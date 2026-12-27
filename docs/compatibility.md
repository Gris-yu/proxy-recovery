# Compatibility and acceptance

| Dimension | Current evidence |
| --- | --- |
| Controller | Windows x64, Python 3.12 locally tested; Windows/Linux Python 3.11–3.13 checks passed in the linked run below |
| Engine | sing-box 1.12.12 only; typed Hysteria2 and VLESS/Reality |
| Local recovery | Separate A/B loopback processes, ports and directories; real engine and HTTPS client |
| Linux server | Ubuntu 24.04 amd64: real disposable-VM loopback/systemd drill passed; Debian 12 and public host acceptance still pending |
| Linux/macOS controller | Ubuntu local recovery with the real engine passed in CI; Linux/macOS remote writes explicitly unsupported |
| Clients | Generated sing-box JSON plus real sing-box controller probe; no mobile/import matrix yet |
| Network | IPv4; local lab listens on loopback only; cloud firewall and UDP availability are not certified |
| Languages | English default; explicit Spanish and simplified Chinese messages; separate translated quick starts |
| Existing services | Fresh targets only; no implicit takeover |
| State | Logical credentials/configuration only; no live traffic quotas or arbitrary databases |

Evidence: [six-platform/version check jobs](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336125)
and [disposable Ubuntu systemd/engine drill](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336102).
The latter verifies a non-root dynamic UID, systemd credentials, real HTTPS,
detached apply interruption, rollback callback and uninstall with retained backups.
It uses loopback and manually triggers the callback; it does not prove public SSH,
cloud firewalls, the full 180-second delay, mobile clients or a recovery SLA.

No 5/10-minute recovery SLA is published. Initial targets require a pre-provisioned
B, available credentials and matching cached binaries; no measured cross-VPS
timings exist. RPO is the age of the latest verified external bundle, not a
scheduler interval. There is no automatic scheduler in this alpha.

Self-signed Hysteria2 TLS is explicitly pinned in client JSON. Other clients may
need a different import format. Do not advertise mobile compatibility without
testing it. No DNS/TTL, subscription refresh or seamless failover guarantee exists.
