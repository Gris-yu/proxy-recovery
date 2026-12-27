# Proxy Recovery v0.1.0-alpha.2

English-first internationalization update. This remains an early alpha.

- English is the default interface language on every operating system, regardless
  of the system locale. Other languages require explicit selection.
- Adds a complete Spanish CLI message catalog and a Spanish quick start.
- Language navigation lists English, Spanish, then simplified Chinese.
- Default documentation and release notes are English. Translations are separate pages.
- Adds regression coverage for English defaults under a Chinese system locale and
  stable JSON results across all three supported message catalogs.

The recovery workflow and its acceptance boundaries are unchanged: actual-engine
loopback A → external backup → A stopped → B restored → HTTPS client verification
for Hysteria2 and VLESS/Reality. The experimental Linux SSH/systemd worker still
requires real disposable-VM acceptance. No production server was changed.

Not production-ready. No mobile import guarantee, quotas, automatic failover,
subscription endpoint, automatic certificate renewal or recovery-time SLA.
See ROADMAP.md and docs/acceptance.md. Obtain sing-box separately from its official
release. Attached wheel, source distribution and checksums contain no engine
binaries, private keys or recovery bundles.
