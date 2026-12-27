# Proxy Recovery v0.1.0-alpha.1

First early alpha of recovery-first self-hosted proxy management.

The key workflow is **A unavailable → external encrypted backup → rebuild B →
real client HTTPS verification**, without contacting A during recovery.

Included: typed sing-box 1.12.12 configuration; portable encrypted bundles;
expiring recovery plans and drift checks; explicit write authorization; loopback
deploy/backup/stop/recover; private client JSON export; English/Chinese messages;
minimal read-only-by-default MCP with actual stdio contract coverage.

Local real-engine drills cover Hysteria2 and VLESS/Reality. The experimental
Linux SSH/systemd worker has command-boundary transaction tests, **not real
Linux VM or public VPS acceptance**. No production server was changed.

Not production-ready. No mobile import guarantee, quotas, automatic failover,
subscription endpoint, certificate renewal, recovery-time SLA or general OS
restore. See ROADMAP.md and docs/acceptance.md for remaining work and evidence.

Install the attached Python wheel into an isolated Python 3.11+ environment, or
use the source distribution. Obtain sing-box separately from its official
release and verify its provenance. Attachments do not contain third-party engine
binaries, private profiles, keys or recovery bundles. SHA256SUMS identifies the
build artifacts; it is not a publisher signature.

中文：这是早期预发布，已完成两种协议的本机真实程序 A→B 恢复演练。公网备用机、
Linux 实机和手机客户端尚未验收；现有生产服务未改动。请仅在隔离环境试用。
