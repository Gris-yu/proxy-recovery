# Roadmap and release gates

## 0.1 alpha: implemented

- Typed logical config and profiles, schema export, English-default messages with
  explicit Spanish and simplified Chinese options.
- Portable authenticated encrypted recovery bundles and explicit binary checksums.
- No-A planning, expiring plans, drift checks, explicit apply grants, job receipts.
- Actual-engine loopback A→backup→A down→B→HTTPS-client drill for two protocols.
- Experimental detached Linux worker with rollback timer and command-boundary tests.
- Minimal workspace-constrained MCP using the same service core.

## P0 acceptance still required before beta

- Real disposable Debian/Ubuntu systemd installation, SSH-loss, timer and rollback
  drills. Fake systemd tests are not substitutes.
- Test platform-specific independent management routing and restrictive Windows ACLs.
- Verify the chosen mobile/desktop client import, reconnection and export format;
  add QR output only once its credential handling is reviewed.
- Persist probe evidence with timestamps without implying permanent connectivity.
- Service privilege reduction, installer/uninstaller lifecycle, upgrade and
  recovery from partially completed controller tasks.
- Design and test quota state/age/cycle semantics before accepting quota config.
- Clarify certificate lifecycle and implement identity rotation and renewal.
- Add interactive configuration wizard and read-only diagnostics export.
- Repeated cross-host recovery measurements and first independent English-language user trial.

## P1

External subscription endpoint, warm standby, background backup and notifications,
additional controller platforms, additional clients and recovery storage adapters.

## Deferred

Automatic failover/failback, cloud purchasing/API orchestration, global strongly
consistent quotas, billing, multi-tenancy, additional engines, general OS recovery,
native mobile apps and plugin marketplace.

Release names reflect evidence: alpha until cross-host acceptance; beta after
repeatable independent trials; stable only after documented reliability and
operational lifecycle checks. A single local pass is not a stable-release gate.
