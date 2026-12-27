# Release checklist

Keep incremental P0 fixes untagged on main. Do not create another release merely
for code changes. A new public release needs a meaningful usable milestone and
the appropriate real-B/client acceptance evidence. Existing alpha artifacts are
not overwritten; release-text language corrections do not create a new version.

1. Run unit, contract and failure tests. Run actual-engine integration tests with
   explicit pinned engine input. Record counts and skips accurately.
2. Run ruff and dependency consistency checks. Build wheel and sdist; install
   the wheel in a clean environment and exercise CLI and language resources.
3. Check git-tracked files and build contents for keys, bundles, private paths,
   real host identifiers, binaries and accidental logs. Fixtures generate all
   identities at runtime; private source backups must never enter the repository.
4. Record exact tested dependencies, build hashes, test conditions and limitations.
5. Tag `v0.1.0-alpha.2` (package `0.1.0a2`), publish as a **prerelease**, and attach
   our wheel, sdist and SHA256SUMS only. Do not attach sing-box or recovery material.
6. Verify the public commit, tag, release text and attachment hashes. GitHub CI
   completion is checked separately from local checks; do not claim it passed
   until the corresponding run is complete.

This release must say: Windows loopback recovery accepted; no production changes;
Linux worker and mobile clients not yet accepted. No recovery SLA and no automatic
failover. The public release can be useful for review without claiming maturity.
