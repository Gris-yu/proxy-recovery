# Changelog

## Unreleased

P0 reliability work: protected private-file ACLs, offline configuration wizard
and redacted diagnostics, timestamped probe evidence, offline credential/certificate
rotation, interrupted-job reconciliation, exact-unit uninstall, dynamic systemd
users and credentials, and transactional rollback/drift handling. Adds quota
recovery semantics without claiming live enforcement. Adds an isolated Linux
systemd drill and a complete disposable-B acceptance checklist. No new release
is created for this incremental work.

## 0.1.0a2 / v0.1.0-alpha.2

English is now the explicit default on every operating system; system locale
no longer selects the interface language. Adds Spanish CLI messages and a
Spanish quick start, listed before simplified Chinese. Default documentation
and release notes are English; translations live on separate language pages.
Recovery behavior and acceptance limits are unchanged.

## 0.1.0a1 / v0.1.0-alpha.1

Initial early alpha: portable encrypted service identity, typed sing-box 1.12.12
configuration, no-source recovery plans, loopback apply/backup/stop/restore,
real-client HTTPS verification, English/Chinese messages and minimal MCP.

Includes an experimental clean-target Linux SSH/systemd worker. Public VPS,
real Linux service lifecycle and mobile imports have not been accepted. No
production-readiness, quota support or automatic failover claim is made.
