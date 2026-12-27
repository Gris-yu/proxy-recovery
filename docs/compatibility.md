# Compatibility and acceptance / 兼容与验收

| Dimension | Current evidence / 当前证据 |
| --- | --- |
| Controller | Windows x64, Python 3.12 locally tested; 3.11–3.13 CI configured, not a passed CI claim |
| Engine | sing-box 1.12.12 only; typed Hysteria2 and VLESS/Reality |
| Local recovery | Separate A/B loopback processes, ports and directories; real engine and HTTPS client |
| Linux server | Debian 12 / Ubuntu 24.04 amd64 systemd worker implemented; no VM acceptance yet |
| Linux/macOS controller | Local Linux path provided but not accepted; remote writes explicitly unsupported |
| Clients | Generated sing-box JSON plus real sing-box controller probe; no mobile/import matrix yet |
| Network | IPv4; local lab listens on loopback only; cloud firewall and UDP availability are not certified |
| Languages | English / simplified Chinese messages and bilingual essential docs |
| Existing services | Fresh targets only; no implicit takeover |
| State | Logical credentials/configuration only; no live traffic quotas or arbitrary databases |

No 5/10-minute recovery SLA is published. Initial targets require a pre-provisioned
B, available credentials and matching cached binaries; no measured cross-VPS
timings exist. RPO is the age of the latest verified external bundle, not a
scheduler interval. There is no automatic scheduler in this alpha.

不承诺公网恢复耗时；当前没有跨 VPS 计时。RPO 由外部最新成功备份年龄决定，当前未实现自动调度。

Self-signed Hysteria2 TLS is explicitly pinned in client JSON. Other clients may
need a different import format. Do not advertise mobile compatibility without
testing it. No DNS/TTL, subscription refresh or seamless failover guarantee exists.
