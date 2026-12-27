# Product messaging and discoverability

## One sentence

Restore your self-hosted proxy on a replacement server—even when the original VPS is offline.

## Short repository description

Backup and restore managed sing-box proxies on a replacement VPS. Encrypted recovery bundles, CLI and MCP for Hysteria2 and VLESS/Reality. Early alpha.

## Search intent, not keyword stuffing

| Reader's question | Useful destination |
| --- | --- |
| How do I back up and restore sing-box? | sing-box-backup-restore.md |
| How do I move sing-box to another VPS? | Host migration section and disposable-B checklist |
| What if my VPS is down and SSH no longer works? | External backup prerequisites and offline-source recovery |
| How do I restore Hysteria2 or VLESS/Reality? | Supported protocols, engine version and client validation |
| Can an AI configure or recover my proxy? | CLI/MCP documentation, scopes and credential boundaries |

Use these phrases where they describe actual behavior: titles, the first paragraph,
scenario headings, FAQs and link labels. Do not repeat them artificially or add
unrelated protocols solely for search traffic. Search visibility is a hypothesis,
not a guarantee of demand or ranking. Review GitHub traffic/referrers and actual
support questions after a usable release; no search-volume data is claimed here.

## Evidence before promotion

Suggested repository topics, when updating metadata: `sing-box`, `hysteria2`,
`vless`, `backup`, `restore`, `disaster-recovery`, `server-migration`, `self-hosted`,
`cli`, `mcp`. These are suggestions, not a claim that repository settings were changed.

A useful demo shows a verified request through A, an external backup, A stopped,
B restored, and a real client request through B. Disclose whether A/B are loopback
processes, disposable VMs or public hosts. Show failure handling as well as success.
The next meaningful announcement should follow public B/client acceptance, not
every incremental commit. No promotional posts or messages are sent automatically.

Avoid claims such as production-ready, instant failover, zero downtime, one-click
recovery for any server, universal client compatibility or unlimited AI automation.
English is the default, with Spanish before simplified Chinese in language links.
