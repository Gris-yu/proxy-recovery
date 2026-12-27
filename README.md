# Proxy Recovery — sing-box backup and restore

**Restore your self-hosted proxy on a replacement server—even when the original VPS is offline.**

Encrypted recovery bundles, reviewed recovery plans and real-client HTTPS checks
for managed **sing-box, Hysteria2 and VLESS/Reality** deployments. Operate it
yourself through the CLI, or let an AI assistant use the same core through MCP.

[English](README.md) · [Español](docs/README.es.md) · [简体中文](docs/README.zh-CN.md)

[Recovery runbook](docs/recovery.md) · [Support matrix](docs/compatibility.md)

**Early alpha:** actual-engine recovery is tested in isolated labs. Public VPS
and mobile-client acceptance remain required. Start with a disposable test
environment; no recovery-time SLA or automatic failover is claimed.

## Your server failed. What do you restore from?

| Situation | Recovery path |
| --- | --- |
| Your VPS is unreachable and you cannot SSH into it | Use an encrypted bundle already stored outside that server; recovery does not contact A |
| You want to move your managed proxy to another VPS | Rebuild typed configuration for B, preserve the intended service identity, and export the new client endpoint |
| You have a backup but have never tested it | Stop a test A, restore B, and verify an actual HTTPS request through the proxy |
| You want AI help without handing it raw server secrets | Use workspace-scoped MCP tools, explicit host authorization and redacted diagnostics |

The core workflow is **back up A → keep a copy outside A → restore B → verify a
real client connection**. A service reporting “running” is only one checkpoint.

[Try the local recovery drill](#quick-start-safe-local-lab) ·
[Read the sing-box backup and migration guide](docs/sing-box-backup-restore.md) ·
[Prepare a disposable replacement server](docs/test-b-acceptance.md)

Development on `main` includes [unreleased P0 work](docs/p0-development.md).
Incremental fixes are tested without creating new releases. Public-host testing
will use the [complete disposable-B checklist](docs/test-b-acceptance.md).

English is the default on every system. Other languages are explicit opt-ins:
`--lang es` for Spanish and `--lang zh-CN` for simplified Chinese. System locale
does not change the default. Machine-readable keys, configuration fields and JSON errors stay stable.

## What it does

- Generates typed Hysteria2 or VLESS/Reality configurations for sing-box 1.12.12.
- Packages logical service identity plus operator-verified platform binaries in
  an authenticated encrypted bundle, with a separate portable recovery key.
- Plans recovery without contacting A, refuses changed/expired plans, and
  requires explicit write authorization.
- Runs isolated loopback deployments; provides an **experimental**
  pinned-SSH/systemd worker for clean disposable Debian 12 / Ubuntu 24.04 targets,
  with a dynamic service UID and systemd-provided configuration credentials.
  [The Ubuntu CI drill](https://github.com/Gris-yu/proxy-recovery/actions/runs/52081336102)
  verifies this lifecycle locally; public VPS and Debian acceptance remain separate.
- Exports private sing-box client JSON and performs a real HTTPS-through-proxy test.
- Exposes workspace-scoped MCP tools, read-only by default. English, Spanish and
  simplified Chinese messages share stable machine-readable results.

## Quick start: safe local lab

Python 3.11+ and a trusted sing-box **1.12.12** binary for your controller are
required. Download it from the [official release](https://github.com/SagerNet/sing-box/releases/tag/v1.12.12),
verify the source and expected digest independently, and extract it outside this repository.
The tool never fetches or executes arbitrary bundle scripts and does not auto-update engines.
No engine binaries are included in our releases.

```text
python -m pip install ".[mcp]"
vpnctl --help
vpnctl --lang es --help
vpnctl init --output service.json --protocol hysteria2
vpnctl keygen --output recovery.key
vpnctl bundle create --spec service.json --key recovery.key --output initial.prb --artifact windows-amd64 PATH_TO_SING_BOX_EXE EXPECTED_SHA256
```

Use a **private working directory outside the repository** for all following
files. Copy `examples/host.local.windows.json` to `a.json` and `b.json`, set names
to `a` / `b`, and choose distinct unoccupied ports in their `ports` maps.
On Linux, use the Linux example and `linux-amd64` binary instead. The Ubuntu
loopback workflow is tested; Linux remote-management routing remains unsupported.

```text
vpnctl doctor --host a.json --state state-a --spec service.json
vpnctl recover plan --bundle initial.prb --key recovery.key --host a.json --output plan-a.json
vpnctl recover apply --bundle initial.prb --key recovery.key --host a.json --plan plan-a.json --state state-a --allow-write
vpnctl client verify --bundle initial.prb --key recovery.key --host a.json --protocol hysteria2 --work probe-a
vpnctl backup --host a.json --state state-a --key recovery.key --output backup.prb
vpnctl lab stop --state state-a --allow-write
vpnctl recover plan --bundle backup.prb --key recovery.key --host b.json --output plan-b.json
vpnctl recover apply --bundle backup.prb --key recovery.key --host b.json --plan plan-b.json --state state-b --allow-write
vpnctl client verify --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --work probe-b
vpnctl client export --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --output client-b.json
vpnctl lab stop --state state-b --allow-write
```

`client verify` defaults to an HTTPS request to example.com; the automated
integration drill instead uses a private local TLS fixture, without internet
access. Each probe directory must be new. Client configurations and lab release
directories contain plaintext credentials: protect and delete them after use.

The tool generates a self-signed service certificate and pins it in exported
Hysteria2 client configurations. It never sets `insecure: true`. Certificate
expiry is checked; certificate rotation and renewal automation are not implemented.
VLESS/Reality requires a suitable TLS 1.3 handshake destination; choose it explicitly
and confirm network reachability. This is not a general config importer.

## AI / MCP

```text
vpnctl mcp serve --workspace /absolute/private/workspace
```

The workspace holds `recovery.key`, encrypted bundles and host profiles. Tools
cannot traverse outside it; results contain no keys or client secrets. To
pre-authorize a specific profile for apply, add `--allow-host b.json` when
starting the server. Treat the entire workspace and server process as trusted;
MCP is not an OS sandbox. Never grant an agent unrelated filesystem access.
See [MCP contract](docs/mcp.md).

## Development and verification

```text
python -m pip install -e ".[dev,mcp]"
python -m pytest -q
python -m ruff check .
python -m build
```

For the real-engine loopback tests, set `PROXY_RECOVERY_TEST_ENGINE` to the full
path of a trusted sing-box 1.12.12 executable, then run pytest. Without it, those
tests are visibly skipped. The Reality fixture needs free loopback TCP port 443;
if unavailable, that specific drill is skipped. No production host is contacted.

Use [the release checklist](docs/release.md) before publishing. This repository
does not ship personal server backups, credentials or historical production logs.
Original project code is MIT; sing-box is a separately obtained GPL-licensed
dependency. See [third-party notes](THIRD_PARTY.md).
