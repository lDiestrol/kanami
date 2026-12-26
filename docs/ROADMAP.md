# Kanami roadmap

English · [Русский](ru/ROADMAP.md)

The [requirements registry](REQUIREMENTS.md) defines obligations and acceptance
criteria. The [project status](STATUS.md) (Russian) records current results and
blockers. When the sequence changes, update this roadmap with the dependencies,
rationale, and affected IDs. Promotion, release publication, and production
operations each require the corresponding separate authorization.

| Stage | Dependencies and outcome |
| --- | --- |
| F-00 and F-01.1 | Inventory accepted. The permanent GitHub branch `beta` was created from verified `main`. |
| F-01a and F-01a.R2 | Documentation foundation, sanitized public material, requirements registry, and documentation privacy policy. The local result was accepted and remains unpublished. |
| F-01b | Core English and Russian documentation pairs prepared locally for review. Plan one documentation PR with F-01a after separate authorization. Remaining translations are listed below. |
| F-01.FINAL | Finalize bilingual documentation and the Forgejo workflow. Owner review, publication and acceptance in `beta` are separate gates. |
| F-02 | Closed. CI on integrated `beta` confirmed the mirror trigger and successful quality gates. |
| F-03 | Integrated in `beta`. Version and channel selection, bilingual CHANGELOG and [release metadata v1](RELEASE_METADATA.md). Package and tag assignment need separate approval. |
| F-04 | Architecture approved. Systemd-first on Debian 13 amd64, CPython 3.13 and PostgreSQL 17. [F-04.B artifacts and manifest](RELEASE_ARTIFACTS.md), [F-04.C trust verification](RELEASE_TRUST.md) and [F-04.D release preparation](RELEASE_CI.md) are integrated in `beta`; the release-infrastructure baseline is `3fd4aad62228ac7432798c7e2957d00302108757`. Feature CI `51835949571` and beta CI `51836337600` succeeded, but ordinary CI does not confirm hosted Release CI. F-04.R completed with five MEDIUM and two LOW findings; F-04.R2 is in progress. Formal release-infrastructure acceptance remains open. Installer v2 and Docker-first are suspended. |
| F-05 | Integrate the owner-approved `AGPL-3.0-only` transition, retaining historical MIT rights and third-party notices. Independent review and owner acceptance precede U-01. The [source and redistribution gates](RELEASE_ARTIFACTS.md#corresponding-source-and-redistribution) apply to the release. |
| U-01 | Discover releases and validate their metadata and eligibility under the release identity, conflict, verification-state and high-water contracts in [RELEASE_TRUST](RELEASE_TRUST.md), including confirmed first initialization, previously initialized state loss and unknown-history scenarios. |
| U-02 | Plan the bilingual Hybrid Update Center (Option D) in the existing Web Admin. Deliver catalog and status views before installation, including explicit conflict status and blocking reasons. |
| U-03 | Design the standalone Rust Lifecycle and its least-privilege systemd operations. Verify release origin before installation. The OPEN — DEFERRED F04R-06 gate in [RELEASE_ARTIFACTS](RELEASE_ARTIFACTS.md) must be resolved before implementation of the corresponding U-03/U-04 activation, installation and recovery paths begins: exact `from_heads` semantics, alternatives versus exact active Alembic head set, actual PostgreSQL/Alembic state mapping, running/supplied Lifecycle compatibility, unknown migration requirements, unknown rollback conditions and signed-contract evolution rules. High-water bootstrap and recovery acceptance must distinguish confirmed first initialization from state loss/unknown history and keep installation fail-closed when the trusted boundary cannot be confirmed. Installer v2 and Docker-first are suspended. |
| U-04 | Persist operation history, rehearse interrupted updates, and verify compatible application rollback and separate data recovery. The F04R-06 compatibility gate must be resolved before implementation of the corresponding activation, installation and recovery paths begins; recovery acceptance must preserve the previously established trusted high-water boundary, distinguish state loss from confirmed first initialization and fail closed when compatibility or the boundary is unknown. |
| U-05 | Accept the update system in an isolated environment, including migrations, fault recovery, singleton collectors, privileges and artifact provenance. Review security independently. Follow the ordered steps in [RELEASE_CI](RELEASE_CI.md): U-05.A local acceptance; separate source promotion gate `beta` → `main`; U-05.B hosted acceptance including the owner-authorized offline signing checkpoint before signed release verification; separate release publication gate; and separate production deployment gate. Hosted Release CI and formal U-05 acceptance remain open. |
| Initial Deployment | Requires separate authorization, rehearsal, and clearance from the security review. |
| B-01–B-09 | Backup & Recovery: architecture, PostgreSQL, configuration, storage, integrity, retention, Web Admin, pre-update backups, and restoration. |

## Next release boundary

**`0.2.0` — Lifecycle & Update Center (proposed).** The release includes
completed documentation, CI and quality gates, versioning and
Stable/Beta/Candidate channels, verifiable release artifacts and Release Notes,
Rust Lifecycle, the Web Admin Update Center, update history, recovery procedures
and isolated acceptance of the update system. The owner performs the initial
production transition manually after isolated acceptance. New Discord bot
features are outside this release.

**`0.2.1` — Discord Privacy Patch (proposed).** Address Discord command privacy
in the following patch. It is intended to be the first practical update through
Web Admin. Package versions and release publication require separate approval.

Unified command presentation, interactive help, graphical activity, game and
social analytics, and achievements remain later work. Modular subsystems and
mini-bots are a long-term direction.

Repository Publisher is archived separately and on hold. Kanami uses Forgejo's
built-in mirroring and has no dependency on Publisher.

See the [architecture overview](ARCHITECTURE.md) (Russian) for the supported implementation.

## Dependency management backlog for F-02

These items are proposed for a separate F-02 decision.

| ID | Proposal |
| --- | --- |
| DEP-01 | Audit existing Dependabot PRs before deciding how to handle each. Review package versions, advisories, lockfile diffs, compatibility, target branches, and CI. |
| DEP-02 | Target `beta` for routine version updates and check weekly. |
| DEP-03 | Group compatible patch and minor updates. Review major updates separately. |
| DEP-04 | Retain Dependabot alerts and security updates. Use a security hotfix policy for the default branch `main` and synchronize fixes back to `beta`. |
| DEP-05 | Scan direct and transitive dependencies for known vulnerabilities. |
| DEP-06 | Add Cargo support after a Rust workspace exists. |
| DEP-07 | Check Docker base images and GitHub Actions dependencies. |
| DEP-08 | Require CI, review, and the owner's explicit authorization before any dependency PR merge. Keep auto-merge disabled. |

Keep Dependabot enabled. Review the existing PRs separately from changes to
the update schedule or target branch.

## Translation backlog

The [documentation guide](README.md) records current coverage and the rules for
updating both languages. Translate the Web Admin deployment guide as a separate
operations task. Review `ARCHITECTURE.md` and `STATUS.md` section by section
before translating the long current documents. Record future ADRs and technical
contracts with matching IDs across languages as translations are added. Keep
historical smoke reports as evidence in their existing language. Translate a
specific report only if it is needed.
