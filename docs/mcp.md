# MCP contract

Install `.[mcp]`. This release intentionally pins the SDK major below v2 and uses
the official v1 `FastMCP` API. Protocol compatibility is negotiated by that SDK;
this is not a universal AI-client compatibility claim.

Launch with `vpnctl mcp serve --workspace ABSOLUTE_PRIVATE_DIRECTORY` using stdio.
Use your own absolute executable path in your AI client's server configuration.
Keep `--allow-host` absent for read-only operation. A typical authorized argument
list is `["mcp", "serve", "--workspace", "...", "--allow-host", "b.json"]`.

| Tool | Access | Result |
| --- | --- | --- |
| verify_backup | local read | Authenticated metadata, age, supported platforms |
| create_recovery_plan | writes only a new local plan | Plan metadata and relative plan filename; no server access |
| apply_plan | explicit startup profile grant | Same execution core as CLI; stage/job ID |
| get_status | read | Local owned process state |
| get_job | read | Local receipt or remote job status |
| validate_config | local read | Typed logical configuration validation |
| export_diagnostics | local read | Whitelisted offline diagnostics and historical probe summary |

All tools produce schema-described structured results and text compatibility
content via SDK conversion. Stdout is reserved for MCP; errors are safe codes,
not raw subprocess output. Tools do not return keys, server private material or
client credentials. CLI is required for secret-bearing client exports and
initial key creation. Arbitrary shell, URL fetch and arbitrary file writes are
not exposed as MCP tools.

All resource arguments are workspace-relative; absolute paths, `..`, and symlink
escapes are rejected. Startup grants bind the profile path and digest (including
known-hosts contents), so subsequent host changes require restarting with new
authorization. Paths inside the trusted host profile can reference the operator's
SSH key/trust store; tool callers cannot supply those paths separately.

MCP is not a sandbox. The controller, workspace, key and installed server code
must be trusted. Use OS isolation for untrusted agents or additional servers.

