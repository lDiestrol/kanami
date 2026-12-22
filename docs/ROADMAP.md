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
| F-02 | Configure CI for `main` and `beta`, establish required checks, and apply protections after separate authorization. Isolate publishing and add an explicit approval gate. Consider the dependency backlog below. |
| F-03 | Define channels, versioning rules, and the EN/RU release note contract. |
| F-04 | After F-02 and F-03, choose the trusted artifact format, verifiable manifest, provenance, SBOM, key policy, and catalog. Check compatibility with the agreed deployment profile. |
| Lifecycle Architecture | After reviewing F-04, installer v2, and Docker-first, approve a separate ADR for RPC, privileges, platforms, journaling, locks, PostgreSQL, and recovery. |
| Rust Release Verifier | Once the trust and format contracts are defined, verify acceptance of genuine releases and rejection of substitutions, incorrect channels, and stale metadata. |
| Rust Lifecycle Service | After the ADR and Verifier, implement local RPC, diagnostics, a durable operation journal, locking, and a recovery CLI. |
| Rust Updater | After Lifecycle Service, verify staging, blocking incompatible migrations, activation, readiness, retention, and recovery in a disposable environment. |
| Web Admin Updates | Integrate status and the catalog first, then authorized manual installation and compatible rollback. Verify REQ-UPD-01–05. |
| Acceptance and Security Review | Run isolated unit and integration tests, fault injection, migration and singleton collector checks, and checks for Web/IPC privileges and artifact origin. Follow acceptance with independent security review. |
| Initial Deployment | Requires separate authorization, rehearsal, and clearance from the security review. |
| B-01–B-09 | Backup & Recovery: architecture, PostgreSQL, configuration, storage, integrity, retention, Web Admin, pre-update backups, and restoration. |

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
