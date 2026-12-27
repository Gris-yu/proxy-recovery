# Back up and restore sing-box on a replacement VPS

If your proxy server disappears, a configuration file stored only on that same
server cannot help you rebuild it. Prepare the recovery material while the
server works, store a verified copy elsewhere, and test the complete restore.

Proxy Recovery is an early-alpha CLI and MCP tool for **managed sing-box backup,
restore and VPS migration**, including Hysteria2 and VLESS/Reality. This guide
describes its actual supported workflow, not a general importer or a recovery SLA.

## Can I restore a proxy when the original VPS is offline?

Yes, for a deployment managed by this tool, if you already have a verified
external recovery bundle, its separate key, the required platform engines and
a compatible replacement host. The restore plan does not contact the original
server. A missing backup or lost recovery key cannot be reconstructed by AI.

The bundle preserves logical service configuration and credentials. The target
profile supplies B's endpoint and ports. This lets the tool regenerate machine-
appropriate configuration rather than copying an entire OS or SSH setup.

## What should a sing-box recovery backup contain?

- The logical protocol and port configuration.
- The intended client authentication and TLS/Reality identity.
- The fixed engine version and verified platform binaries needed for recovery.
- An authenticated encrypted package plus a separately recoverable key.
- A recorded creation time, so the age of missing changes is visible.

Do not put your only recovery key on the failed server. Keep an external copy
of the bundle, and prove that another controller directory can open it. This
project's bundle format is for its own managed deployments; arbitrary existing
sing-box JSON or control-panel databases are not imported automatically.

## How do I migrate to another VPS?

1. Back up the managed source and verify the encrypted bundle.
2. Prepare a clean compatible B and a test-only host profile. Verify the SSH key
   independently and establish a management path that does not depend on A.
3. Generate a recovery plan, review its destination and ports, then apply it
   with explicit write authorization.
4. Query the job result. Export B's new client configuration.
5. Make a real TLS-verified HTTPS request through B, then test your chosen
   client from a separate network. Record both results and their times.

See [the command-by-command local drill](../README.md#quick-start-safe-local-lab)
and [the full replacement-server checklist](test-b-acceptance.md). Public VPS
acceptance is a separate gate; local loopback success does not prove cloud
firewall rules or mobile imports.

## Will Hysteria2 or VLESS/Reality switch automatically?

This build uses an explicit, operator-triggered recovery. You export and import
the replacement endpoint; it does not promise transparent switching, subscription
refresh, DNS propagation or automatic failback. An old running A must not be
mistaken for a fenced source. If A may be compromised, rotate the identity and
redistribute new client profiles rather than reusing possibly exposed secrets.

## Is this the same as upgrading the sing-box configuration format?

Moving a managed service from VPS A to VPS B is a **host migration**. Adapting
configuration syntax to a newer sing-box release is a different task. This
project currently pins 1.12.12; consult the upstream
[configuration migration documentation](https://sing-box.sagernet.org/en/docs/migration/)
for engine-version changes. Do not assume a host restore also upgrades the engine.

## Why use CLI or MCP for recovery?

CLI provides a repeatable path you can inspect and script. MCP lets an AI
assistant validate configuration, inspect safe diagnostics and operate an
explicitly authorized recovery plan using the same execution core. The AI
receives metadata and safe error codes; credentials remain in the trusted
controller workspace. You can complete the workflow without an AI subscription.

## What counts as a successful restore?

File integrity, process startup and client connectivity are three different
checks. Save timestamped evidence of a real request through B while the test A
is unavailable. Use an independent network to rule out hidden routing through
an existing proxy. [Compatibility](compatibility.md) and
[unreleased P0 status](p0-development.md) describe what has and has not been tested.
