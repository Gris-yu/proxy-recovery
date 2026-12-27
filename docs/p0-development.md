# P0 development status (unreleased)

Incremental work stays on main without new tags or releases. Existing alpha
attachments remain immutable. Another release requires a meaningful usability
milestone and the public B/client acceptance gates, rather than every code change.

## New offline and local capabilities

```text
vpnctl init --interactive --output service.json
vpnctl diagnostics --host b.json --state state-b --output diagnostics.json
vpnctl bundle rotate --bundle backup.prb --key recovery.key --mode certificate --output renewed.prb
vpnctl bundle rotate --bundle backup.prb --key recovery.key --mode identity --output rotated.prb
vpnctl client verify --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --work new-probe --state state-b
vpnctl job reconcile --host b.json --state state-b --job-id JOB_ID --allow-write
vpnctl uninstall --host b.json --state state-b --job-id JOB_ID --allow-write
```

English remains the default. Spanish precedes simplified Chinese in language
navigation. Rotation creates a new encrypted bundle; it never deploys or changes
production. Certificate mode preserves service passwords and Reality identity;
identity mode replaces them too. Both require appropriate client re-export.
Expired bundles may be opened only by the dedicated renewal path; normal recovery
still rejects expired Hysteria2 material.

Private output files use a protected Windows DACL for the current owner, SYSTEM
and Administrators, or mode 0600 on POSIX. The ACL is set before writing secret
bytes and is verified in Windows tests. Unrelated parent directories are not
re-permissioned. Application-owned state directories are restricted explicitly.
Local probe client profiles are removed after completion or engine-check failure.

Probe evidence contains UTC time, input digests and pass/fail state, not raw URLs
or client secrets. Diagnostic export is whitelist-based and offline; it does not
read raw logs, return server addresses or assert a current client connection from
old evidence. Reconciliation stops only a recorded owned process; it never blindly
relaunches an interrupted job. Missing launch records require manual review.
The small process-creation→journal gap on a hard controller kill is not claimed
to be fully eliminated; normal exceptions and recorded interruptions are handled.

## Remote reliability changes

The managed service now uses DynamicUser and LoadCredential, with a separate
traversable read-only engine path and root-only configuration/recovery payloads.
Only unprivileged ports are generated; capabilities are dropped. Netlink sockets
remain available for interface/route queries; the service has no network-admin
capability. Apply and
rollback share a transaction lock. Unknown/modified units cause review-required,
not a false successful rollback. Failed or uncertain submissions stay reviewable
and block a new installation until reconciled. Uninstall verifies the exact
owned unit, unregisters it and retains backup inputs; no recursive data deletion.

A dedicated disposable GitHub-hosted Ubuntu workflow tests real engines,
systemd credentials, the non-root UID, detached apply interruption, callback
rollback and uninstall. [This run passed](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336102).
The CI rollback callback is triggered manually for speed; it is not a measurement
of the full timer expiry and does not exercise public SSH loss or cloud routing.

## Quotas: semantics before enforcement

The offline QuotaSnapshot/recovery_decision model records cycle, UTC sampling
time, timezone, limit, used bytes and checkpoint state. Conservative recovery
grants zero because post-snapshot use is unknown. Accepting a stale snapshot is
explicit and may overgrant; an expired/unclean cycle requires review. Reset needs
an explicit new limit and a new cycle. None of these plans enforce traffic or
apply firewall changes. ServiceSpec continues to reject quota configuration until
an actual accounting/enforcement adapter and failure tests exist.

Still required: real public routing and client imports, full timer-expiry and
SSH-loss drills, Debian host acceptance, service update transactions and live
quota enforcement. Certificate scheduling, background backups and subscriptions
remain later work. See [the one-time B preparation checklist](test-b-acceptance.md).
