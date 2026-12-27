# Disposable B: preparation and acceptance checklist

This is the complete preparation list for the public-host acceptance stage.
Do not use an existing production server. No B is needed for local tests or
the GitHub-hosted disposable Linux drill. Do not buy resources automatically.

## Machine requirements

| Item | Requirement |
| --- | --- |
| Ownership | A dedicated, disposable VM you control, with no production applications, personal datasets or mounted production volumes |
| OS | Start with Ubuntu 24.04 LTS amd64, systemd and Python 3 already installed; repeat on Debian 12 amd64 after a clean rebuild for that compatibility claim |
| Resources | 2 GiB RAM, 1–2 vCPU, at least 3 GiB free disk recommended for two-platform recovery payloads and repeated drills; the worker's 512 MiB disk precheck is only a rejection floor |
| Address | Public IPv4 reachable from the controller and test client; no domain is required for the pinned Hysteria2 test |
| Management | Root key login, a pinned SSH host key, provider console access and the ability to rebuild or restore a clean snapshot |
| Existing state | No proxy-recovery systemd unit, no /opt/proxy-recovery tree; selected proxy ports unoccupied |
| Excluded | Containers without a real systemd manager, ARM64, shared machines and servers whose recovery would risk other services |

Cloud and host firewalls must allow the chosen SSH TCP port from the operator's
management network; TCP 24443 for VLESS and UDP 24444 for Hysteria2 from the test
client networks. Restrict sources where practical. Do not disable the firewall
or expose management ports broadly. The tool does not modify those rules.

Outbound access must permit DNS and HTTPS; Reality additionally needs a suitable
reachable TLS 1.3 handshake destination. Transfer the fixed-version binaries
inside the external bundle so recovery does not depend on A or on downloading
an engine during an outage. Keep the controller and server clocks synchronized.

## Controller and credentials

Use a Windows x64 controller with Python 3.11–3.13, the development checkout and
both verified sing-box 1.12.12 binaries (Windows amd64 and Linux amd64). Keep
keys, host profiles and bundles outside the repository in a private workspace.
The SSH key may be an agent identity or a usable dedicated key file; interactive
password prompts are not supported. Do not post keys or passwords in chat.

Create `b.test.json` from `examples/host.ssh.json`, replacing every placeholder:

| Field | What to provide |
| --- | --- |
| name | A test-only alias, for example disposable-b |
| endpoint | B's public IPv4 or an explicitly tested client-facing address |
| ssh_host / ssh_port | B's actual management IPv4 and TCP port |
| identity_file | Local path to a dedicated key, or omit it to use the SSH agent |
| known_hosts | Local path containing B's independently verified host key |
| bind_address | IPv4 of an active physical Windows adapter, not a VPN adapter |
| platform | linux-amd64 |
| ports | vless: 24443 and hysteria2: 24444, matching the firewall rules |

Obtain the host-key fingerprint through the provider console or another trusted
channel. `ssh-keyscan` can collect a key but is not evidence of authenticity.
For example, the console command `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`
reports that public key's fingerprint. Compare before enrolling it in known_hosts.

The operator only needs to supply the **profile path**, confirmed disposable-host
scope, chosen OS and test-client name/version in chat. Secrets stay local.

## Test material prepared before connecting B

1. Generate a test-only service spec with both protocols and a new identity.
2. Start a loopback A and prove an HTTPS request through each protocol.
3. Create and verify an encrypted backup of that managed release, containing both
   platform engines. Copy it outside A's state directory; keep a separate recovery key.
4. Stop only the test A process. Use another controller directory with copied
   recovery materials; do not read A's state during B recovery.
5. Keep an external timestamped record of the source snapshot, engine versions
   and target profile. Never use a production backup for this drill.

## Acceptance sequence and required evidence

| Stage | Action | Pass condition |
| --- | --- | --- |
| 1. Trust and preflight | Verify host fingerprint, independent physical-interface SSH binding, OS/architecture, free resources and port availability; run doctor | Correct disposable host; no VPN-route fallback, changes to SSH/firewall or unrelated services |
| 2. Plan | recover plan with the external bundle and B profile; review the 30-minute plan | A is never contacted; target, ports and owned paths match the intended B |
| 3. Apply | recover apply --allow-write; record job ID and query status | Detached rollback timer armed first; job reaches server_started; service runs with a non-root dynamic UID and systemd-provided config credentials |
| 4. Controller client | Export B profiles and run client verify with --state for each protocol | Actual verified TLS + HTTPS 200 through B; timestamped historical evidence saved |
| 5. Independent client | Import the test profile into the chosen test client on a separate network/device, without changing the production VPN profile | Both protocols perform a real request, with A unavailable and no hidden dependency on the existing production tunnel; record app/version/network |
| 6. Lost controller | Interrupt only the test management connection after job submission; reconnect through the independent channel and query the same job | No duplicate installation; job result remains discoverable |
| 7. Failed transaction | On a fresh baseline, interrupt the detached test apply before commit; allow the armed timer to expire normally | Owned service removed/stopped, request secrets cleaned, accurate rolled_back; record full timer delay separately from manually triggered CI callbacks |
| 8. Drift protection | Modify the tool-owned test unit deliberately, then request uninstall/reconcile | Refuses to remove the changed unit and reports review required; restore the test unit before cleanup |
| 9. Rotation | Create a certificate-renewed or fully rotated test bundle offline, deploy to a clean test target and re-export client profiles | New TLS material works; full identity mode also changes authentication; the old bundle remains untouched |
| 10. Uninstall/reinstall | Explicitly uninstall the identified test job, preserve recovery materials, then use a fresh plan | Only the owned service is unregistered; backup inputs remain; fresh installation is possible |

Record RTO separately as confirmation→server_started and
confirmation→independent-client success. Report snapshot age as the RPO window.
Exclude VPS purchase, provisioning and manual firewall setup from a prepared-B
timing, but disclose them. Do not advertise a recovery SLA from a single run.

## Failure handling and stop conditions

Stop for fingerprint changes, an unexpected machine or existing workload, route
validation failure, unknown unit modifications, missing recovery materials,
partial rollback or unsupported OS/architecture. Do not reset quotas or modify
production to make the test pass. After an SSH timeout query the job before
retrying. `job reconcile` and `uninstall` require explicit write authorization.

The controller-side proxy probe alone does not prove independent public routing.
The separate-network client stage is mandatory while the controller's existing
VPN remains untouched. No claim of transparent client switching is made.

After testing, stop all test jobs, unregister the owned service, save redacted
results externally, then rebuild/destroy only the disposable VM through its owner.
Repeat the full public acceptance on the second supported OS before promising
both. An optional second disposable VM can later provide a real public A; the
first round can use the local A and public B without involving production.
