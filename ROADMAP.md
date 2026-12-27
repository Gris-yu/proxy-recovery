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

Unreleased local additions: configuration wizard, redacted diagnostics, timestamped
probe evidence, offline identity/certificate renewal, private Windows DACLs,
recorded-interruption reconciliation, dynamic systemd users/credentials,
exact-unit uninstall and rollback drift handling. Quota recovery semantics are
tested separately; live enforcement remains unimplemented. See docs/p0-development.md.

- Debian disposable-host acceptance and public Ubuntu/Debian SSH-loss, timer and
  rollback drills. The Ubuntu CI VM loopback/systemd smoke test has passed;
  it does not substitute for public routing or complete timer-expiry acceptance.
- Test platform-specific independent management routing and restrictive Windows ACLs.
- Verify the chosen mobile/desktop client import, reconnection and export format;
  add QR output only once its credential handling is reviewed.
- Verify the systemd privilege/uninstall lifecycle on public test hosts and Debian;
  implement service update transactions and resolve unjournaled hard-kill windows.
- Implement actual quota accounting/enforcement before accepting quota service config.
- Test offline identity/certificate renewal on public clients; add renewal scheduling later.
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

Incremental P0 commits do not create new tags or releases. Use the complete
docs/test-b-acceptance.md checklist when public B testing is ready.
