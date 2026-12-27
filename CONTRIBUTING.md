# Contributing

Use disposable hosts and loopback labs. Never test destructive recovery against
production. Install `.[dev,mcp]`, run pytest and ruff, and describe the exact
environment and any skipped checks in a pull request.

Changes to CLI, MCP or bundle formats need contract tests. New platforms need
an installation and A-offline recovery record before being labelled supported.
English, Spanish and simplified Chinese message keys must match. English is
always the default, regardless of system locale. Additional language choices
are listed before Chinese. Machine fields and
error codes remain English and stable.

Useful first contributions: improve docs, review translations, reproduce recovery
on a disposable Linux VM, or verify a specific client export. Do not submit keys,
bundles, raw profiles or unredacted logs. File support questions with versions,
stage, safe error code and reproduction steps; no credentials are needed.
