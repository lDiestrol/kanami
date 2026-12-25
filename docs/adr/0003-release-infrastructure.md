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
Release identity binds the canonical version to the exact signed manifest
digest; confirmed digest conflicts exclude a version from automatic selection.
Read-only discovery remains distinct from installation eligibility, which
requires protected high-water state. Missing state is never permission for a new
bootstrap: confirmed first initialization, previously initialized state loss and
unknown history are separate fail-closed cases, and recovery must preserve the
previously established trusted boundary under separate authorization. Acceptance
and promotion follow the ordered separate steps in
[the release CI contract](../RELEASE_CI.md): U-05.A local acceptance; source
promotion `beta` → `main`; U-05.B hosted acceptance including the
owner-authorized offline signing checkpoint inside U-05.B before signed release
verification; release publication gate; and production deployment gate.
Retention permits up to three previous application versions. Application
rollback and database recovery are separate. F04R-06 remains OPEN — DEFERRED
and must be resolved before implementation of the corresponding U-03/U-04
activation, installation and recovery paths begins; it does not change Manifest
v1. The owner performs the first production cutover manually after U-05. The
subsequent Discord Privacy Patch is the first planned update through Web Admin.

See [the contract](../RELEASE_ARTIFACTS.md) and [русскую документацию](../ru/RELEASE_ARTIFACTS.md).
