# Recovery runbook

## Prepare before A fails

1. Use a trusted fixed-version binary, typed spec and dedicated host profile.
2. Generate a recovery key and bundle outside the source repository. Store a
   verified external copy of the bundle and a separate recoverable copy of the key.
3. Validate a backup, record its age and conduct a B drill. Checksums are not
   proof that the whole service can recover.

Only deployments created by this tool are supported. `backup` snapshots their
saved logical payload, not arbitrary files changed manually or a live kernel
traffic counter. Changes made outside the tool are not captured.

## Recover

Use `recover plan`, inspect the target, ports and affected managed files, then
`recover apply --allow-write`. Plans expire after 30 minutes and bind the bundle,
host configuration and trust-store digest. All secret fields remain in the encrypted
bundle; plans contain metadata only. The controller and its workspace are trusted.

Do not require A for planning or recovery. Do not stop an unrelated service to
make room for B. Export new client JSON, import it and verify an actual request.

States are deliberately distinct:

| State | Meaning |
| --- | --- |
| planned | No host changed |
| queued, applying | Operation in progress |
| server_started | Engine running; client not yet proven |
| client_verified | Separate probe succeeded |
| failed, rolled_back | Inspect receipt before new operation |

`client verify` returns a separate verification result; current deployment status
does not automatically become permanently verified. Reachability can change.
`status --job-id` reports the job receipt; local `status` without a job reports
live process ownership. Never treat an old successful receipt as current reachability.

## Experimental SSH on disposable B

Windows controller only. B must be Debian 12 / Ubuntu 24.04 amd64 with Python 3
and systemd already installed, root key login, >512 MiB free disk and required
ports allowed by its owner. No cloud resources are bought or firewalls modified.

Pin B's SSH key through an independent trusted channel before use. `ssh_host`
must be an IPv4 address; `bind_address` must be an active physical adapter address.
The controller explicitly binds interface index and source IP; failure stops
the action, with no VPN-route fallback. Use an SSH agent or a dedicated usable
key file. Password prompting and automatic host-key enrollment are not supported.

The bundle must include the Linux binary and, for controller-side client tests,
the Windows binary. Pass `--artifact` twice at creation to package both.
The worker owns only `/opt/proxy-recovery` and its own systemd service. It refuses
existing managed deployments and does not replace SSH, DNS, packages, firewall
rules, unknown services or an existing `/etc/sing-box` tree. A detached rollback
timer is armed and checked before a detached apply task starts. The worker has
a 150-second runtime limit; rollback is scheduled at 180 seconds. Success commits
`server_started`, not end-to-end recovery.

After a timeout query `status --host ... --state ... --job-id PLAN_ID`; do not
resubmit blindly. An interrupted queued job needs explicit review; automatic
resume and adoption of arbitrary partial deployments are not implemented.

The worker passed a disposable Ubuntu CI VM drill using loopback and a manually
triggered rollback callback. Public SSH/routing, natural timer expiry, Debian
and mobile acceptance remain pending. Use only a dedicated clean test host;
do not use it for existing production services.

## Rotation, upgrade and removal

If A might be compromised, generate a new identity/bundle and re-import clients;
do not reuse the old identity. The alpha does not implement quota consistency,
seamless client switching, automatic failback or automatic certificate renewal.

Upgrade the Python package in an isolated environment and keep the previous
wheel plus bundles. Engine upgrades are deliberately rejected: only 1.12.12
is accepted. A future adapter/migration needs a new tested release.

Local lab: `vpnctl lab stop --state ... --allow-write`, verify `running: false`,
then remove only the lab directory you own. `python -m pip uninstall proxy-recovery`
removes the Python package, not backups, exported profiles or remote services.

Disposable SSH test host: review the generated unit, stop/disable
`proxy-recovery.service`, remove that exact owned unit, reload systemd, and remove
only the tool-owned tree after preserving needed backups. Stop corresponding
`proxy-recovery-job-*` / `proxy-recovery-rollback-*` units first if still running.
No automatic remote uninstall is provided in alpha. Never delete an unknown unit.

