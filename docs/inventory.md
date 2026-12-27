# Code inventory and extraction decisions

Static inspection only. No source server was contacted or changed. The private
project stays in place; no source file, private archive or production history
was copied into this repository. The implementation here is new original code.

| Existing component (relative private-project path) | Observed responsibility | Extraction decision |
| --- | --- | --- |
| work/ops.py | DPAPI keys, interface-bound maintenance, backup retrieval and validation, retention, scheduling, terminal | Separate model, transport, storage and CLI; eliminate private library search path and embedded host |
| work/dispatch.py | Restricted health command and streaming config/seed backups; SQLite snapshot | Preserve explicit actions and version pairing; do not copy broad OS/application paths |
| outputs/restore_check.py | Hash and database checks in an isolated directory | Preserve distinction between file validation and actual service restoration; use typed encrypted payload instead of arbitrary extraction |
| scheduled-check.ps1 / scheduled-task.xml | Logged-in Windows periodic task | Not migrated in alpha; no offline monitoring claim |
| Historical deployment acceptance | Files/databases/identity checked; whole-machine restoration not exercised | Treat full A→B service recovery as a new acceptance requirement |
| Historical outage report | Session stopped after stopping services | Detached systemd job with a separately armed rollback task; never depend on the failing tunnel |

Personal coupling removed: fixed server, domain and ports; private user names;
unrelated storage, desktop relay and container services; personal Python paths;
mandatory Windows-only key encryption; claims about mail delivery or always-on
desktop monitoring.

Important difference from the product proposal: the initial alpha prioritizes
recovery transport and verification. Quota state, QR export, task scheduler,
renewal and broader client compatibility remain unimplemented. They are not
silently treated as completed P0 work. See ROADMAP.md for remaining gates.
