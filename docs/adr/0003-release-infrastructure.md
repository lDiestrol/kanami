# ADR 0003 — Kanami release infrastructure

**Decision adopted by the owner.** Kanami v0.2.0 supports Debian 13 amd64,
systemd, CPython 3.13 and PostgreSQL 17. Systemd is the supported architecture
for this release. Installer v2 and Docker-first are suspended. Their historical
ADRs remain as records of those branches.

F-04.B delivers a local engineering archive with an app wheel, locked offline
wheelhouse, migrations, SPDX JSON and SHA-256 inventory. Release Manifest v1
embeds the F-03 metadata. It requires application, Lifecycle, SBOM and
provenance descriptors. An engineering build is not an installable public release.

F-04.C and F-04.D add detached Minisign authorization with the owner's key
outside CI, GitHub Artifact Attestations and publication checks. The owner
publishes a complete, verified GitHub draft manually. Published version, tag,
commit and artifact digests are immutable. The metadata date is informational
at this layer. A UTC date rollover alone does not invalidate authorization.

U-01–U-05 cover discovery, Web Admin, independent Rust Lifecycle, recovery and
acceptance. Discovery checks every 24 hours and again before installation.
Retention permits up to three previous application versions. Application
rollback and database recovery are separate. The owner performs the first
production cutover manually after U-05. The subsequent Discord Privacy Patch
is the first planned update through Web Admin.

See [the contract](../RELEASE_ARTIFACTS.md) and [русскую документацию](../ru/RELEASE_ARTIFACTS.md).
