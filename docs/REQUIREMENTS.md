# Kanami requirements

English · [Русский](ru/REQUIREMENTS.md)

This registry records agreed product and development requirements. IDs are
permanent. See the [project status](STATUS.md) (Russian) for implementation
status and verification results and the [roadmap](ROADMAP.md) for sequencing.
Changing an agreed requirement requires the owner's explicit decision.
Record technical decisions in the [architecture overview](ARCHITECTURE.md)
(Russian) and the corresponding ADR.

## Git and authority

| ID | Requirement | Status and acceptance criteria |
| --- | --- | --- |
| REQ-GIT-01 | Forgejo is the sole private primary repository. GitHub is the full public mirror and hosts public releases. Start `feature/*`, `fix/*`, and `docs/*` from current `beta` unless the task requires a different baseline. `main` is stable and `beta` integrates changes. Start `hotfix/*` from `main` and synchronize released fixes back to `beta`. Preserve the deferred `feature/installer-v2` branch. | Owner-approved policy. Verify protections and CI separately. |
| REQ-GIT-02 | Work branches may include meaningful intermediate commits as needed for development, verification, and checkpoints. | Active policy within an authorized task. |
| REQ-GIT-03 | Review work in a Forgejo PR before integration into `beta`. Prefer Squash Merge with one meaningful final commit. | Active policy. Verify during authorized integration. |
| REQ-GIT-04 | Merging to `beta` and merging to `main` each require the owner's separate, explicit authorization. Development, merging, and publication are authorized independently. | Active policy. Reports and PRs identify which actions have been authorized. |
| REQ-GIT-05 | Automatic merges are prohibited. Passing tests, CI, or review do not grant the owner's authorization. | Active policy. Verify settings and branch protections separately. |
| REQ-GIT-06 | Preserve unfinished branches, worktrees, and local changes. Branch deletion, history rewriting, and force pushes require separate authorization. Worktrees may isolate work within granted permissions. | Active policy. Verify refs and the changes in existing checkouts. |
| REQ-GIT-07 | The final report includes the task name, work branch, baseline and final SHA, work commit count, summary, verification, limitations, risks, and recommended next action. | Active policy. List intermediate commits when necessary. |
| REQ-GIT-08 | Treat every push to Forgejo as potentially public. Review all newly reachable history, file paths, commit messages and PR text. Keep private work local. Squash Merge leaves previously published history accessible. | Active policy. Apply the documentation privacy policy before any push. |
| REQ-GIT-09 | Promote accepted `beta` to `main` with a merge commit to preserve ancestry. Release publication and deployment require separate decisions. Deployment is manual. | Owner-approved workflow. Server protections are reviewed separately. |

Within explicitly granted authority, an assistant may work on an isolated
branch, create intermediate commits, perform local checks, fix errors, and push
the work branch. Opening a PR, merging into each target branch, deleting work
branches, rewriting Git history, force pushing, publishing each Candidate, Beta,
or Stable release, changing repository settings, and deploying to production
each require separate authorization.

Workflow: work branch → review and CI → `beta` → prerelease and candidate testing → owner decision → `main` → Stable. PRs, required CI and protections against force pushes and uncontrolled deletion are planned for `main` and `beta`, with support for a single maintainer. Production updates use eligible published releases with verified artifacts.

## Documentation and privacy

| ID | Requirement | Status and acceptance criteria |
| --- | --- | --- |
| REQ-DOC-01 | Public installation, update, and operations guides are available in Russian and English. The README files cross-link the languages, and technical contracts and examples use a common source. | F-01b prepares the core pairs locally. The roadmap lists untranslated material. Changes to user-facing behavior must update both versions of affected paired documentation. |
| REQ-DOC-02 | The registry, ADRs, roadmap, and status preserve context between sessions. Closing a stage includes updating the affected requirements, decisions, verification records, and open limitations. | The foundation was prepared in F-01a. The documents allow a reader to recover current status, acceptance criteria, and the next atomic task. |
| REQ-PRIV-01 | Public materials describe the product and use clearly synthetic examples. Exclude real environment files, credentials, keys, private addresses and hosts, Discord IDs, personal paths, private infrastructure details, logs, dumps, accounts, and private work sessions from the publication range and artifacts. | Active policy. See the [documentation privacy policy](DOCUMENTATION_PRIVACY.md). |

## CI, releases, and trust

| ID | Requirement | Status and acceptance criteria |
| --- | --- | --- |
| REQ-CI-01 | CI for `main`, `beta`, and work PRs checks lockfiles, Python linting, formatting and tests, isolated PostgreSQL, dependencies, and secrets. When a Rust workspace is introduced, add fmt, Clippy, and cargo test. PR CI is isolated from publishing and does not use production credentials. | Partially implemented. Checks for `main` exist. Expansion is planned for F-02. |
| REQ-REL-01 | CI prepares a verified build. Publishing each release requires the owner's explicit approval tied to the exact artifact. Commits do not trigger automatic publication. | Approved. The approval gate is planned for F-02/F-03. |
| REQ-REL-02 | Stable uses GitHub Release. Beta and Candidate use GitHub Pre-release. The channel comes from release metadata. Use SemVer for public releases, PEP 440 for Python and Cargo-compatible versions for future Rust components. Maintain a CHANGELOG. Each release ties immutable artifacts to its tag and commit SHA. Version independent interfaces and schemas separately if introduced. | Version and channel contracts are prepared in F-03. Artifact identity verification is planned for F-04. |
| REQ-REL-03 | Provide bilingual release summaries in Web Admin and detailed bilingual Release Notes linked from Web Admin. Use applicable sections only. Preserve the approved requirement to aggregate changes from skipped versions. | F-03 prepares the [JSON v1 contract](RELEASE_METADATA.md). Artifacts and trust are planned for F-04. |
| REQ-ART-01 | The server installs trusted, prebuilt artifacts. A verifiable manifest ties together version, channel, SHA, tag, platforms, sizes, digests, compatibility, Lifecycle constraints, migrations, and release notes. Distribution includes an SBOM and provenance or attestation. Verify origin using an established cryptographic mechanism. The policy covers trust roots, rotation, revocation, builder identity, channel substitution, replay, and unauthorized downgrades. | The [release infrastructure ADR](adr/0003-release-infrastructure.md) records the systemd profile and trust choices. The [F-04.B candidate](RELEASE_ARTIFACTS.md) covers manifest and engineering artifacts. The [F-04.C candidate](RELEASE_TRUST.md) covers local verification. Publication and Lifecycle acceptance are separate gates. |

## Lifecycle, updates, and operations

| ID | Requirement | Status and acceptance criteria |
| --- | --- | --- |
| REQ-LIFE-01 | Keep the Python Bot Core, Python Web Admin and PostgreSQL. Prefer Rust for standalone Lifecycle. It owns release verification, update execution, installation lifecycle, component management, health checks and recovery coordination. Web Admin may request authorized lifecycle operations. Arbitrary shell commands, paths and sources, root access and Docker socket access stay outside Web Admin. | Strategic direction approved. Component boundaries, IPC and privilege model require a later design and review. |
| REQ-LIFE-02 | Lifecycle provides release verification, staging, activation, an operation journal, concurrency locks, retry handling, recovery after interruption or restart, compatible rollback, and a recovery CLI. | Planned. Acceptance includes failure scenarios and recovery from durable state. |
| REQ-UPD-01 | Stable and Beta are available in normal mode. Test Candidate is available only to authorized users in advanced mode, which is off by default. Trust and compatibility checks are mandatory in both modes. | Planned. Server-side checks enforce the role, channel, and mode independently of the UI. |
| REQ-UPD-02 | Check manually and automatically every 24 hours by default. Checking leaves Bot and Web Admin running. Catalog failure preserves the last successful result. Show its time in Web Admin and require explicit administrator approval for installation. | Planned. Verify manual and periodic checks, notification and source failure. |
| REQ-UPD-03 | Update notifications appear only in Web Admin, with an unobtrusive indicator. Discord notifications are prohibited. | Planned. Verify that there is no Discord notification. |
| REQ-UPD-04 | Retain the current and up to three prior app versions by default, subject to disk space and recovery policy. Protect active versions and those needed by unfinished operations or recovery. Check database compatibility before app rollback. | Planned. Confirm retention and block incompatible rollback. |
| REQ-UPD-05 | Provide the bilingual Hybrid Update Center (Option D) within the existing Web Admin layout, with purple accents. Show versions, channel, notes and release link, trust, compatibility, migrations, restart and size, and expose operation progress, history and recovery. An authorized administrator explicitly approves installation and service restart. Compatible rollback is manual. The UI does not require a backup checkbox, a particular backup product or a permanent test VM. | Planned. Verify the operator scenarios and access, repeat and concurrency guards. |
| REQ-DB-01 | Block incompatible migrations until safe Backup & Recovery is available. Automatic PostgreSQL schema downgrade and restoration of an older database are prohibited. Application rollback and data recovery have separate compatibility conditions. | Design constraint. Verify refusal on an incompatible schema and recovery without data loss. |
| REQ-TEST-01 | Isolate unit tests and use a test environment for integration tests. Verify interrupted operations and rollback in disposable environments before deployment. Prohibit destructive tests in production, production Discord API access and credentials in automated tests, and concurrent collectors sharing production storage. Candidate or Beta smoke tests in production require the owner's separate authorization. | Active policy. Isolated acceptance and separate authorization are required before cutover. |
| REQ-BACKUP-01 | Built-in Backup & Recovery is a future stage. It covers PostgreSQL and configuration, configurable storage, integrity checking, retention, Web Admin, pre-update backups, and safe restoration. Operation must not require a particular hypervisor or external backup system. | Deferred to B-01–B-09. Acceptance includes verified restoration in an isolated environment. |

Current package metadata declares `0.1.0`. Illustrative public versions are
`1.5.0` (Stable), `1.6.0-beta.2` (Beta, Python `1.6.0b2`) and
`1.6.0-rc.1` (Candidate). These examples are separate from the release history.
The existing Python services and PostgreSQL stay in place. Additional modules
and mini-bots are a long-term direction. Any migration must be justified and
preserve compatibility and user data.

The [next release boundary](ROADMAP.md#next-release-boundary) requires isolated
acceptance of Lifecycle and updates before the owner manually installs the first
release with the update system in production. The following Discord command
privacy patch is planned as the first practical Web Admin update. The proposed
versions are `0.2.0` and `0.2.1`. Assigning a package version and publishing
a release require separate approval.

## Planned Web Admin Updates

Option D adds four tabs to the current Web Admin without a redesign.

- **Overview** shows health, installed and available versions, selected channel,
  a short summary, compatibility, migration and restart requirements, and
  actions to check for updates and approve installation.
- **Releases** lists eligible Stable, Beta and advanced-mode Candidate releases
  by version, date, type, summary and commit SHA, with a link to full notes and
  a selection action for eligible releases.
- **History** shows previous and target versions, date, result, duration when
  available, error details and recovery options.
- **Settings** covers channel, check interval, retention and manual installation.

Show distinct states for no update, unavailable source, incompatibility,
unverified integrity, Beta warning, installation confirmation, progress and
temporary unavailability, restored status after a Web Admin restart, success and
failure. Warn and block installation for unverifiable or incompatible updates.
Execution persists independently of the browser and Web Admin. Application
rollback and data recovery remain separate.

Web Admin summaries use applicable Added, Changed, Fixed, Security, Performance
and Operations sections. Explain changes to behavior, migration and restart
requirements, compatibility and warnings without exposing private infrastructure
or reproducing the Git log. Detailed release notes can add Overview, Database,
Dependencies, Compatibility, Upgrade Notes, Known Issues, Recovery Notes,
Technical Details, Commits and Contributors where relevant. Both levels are
Russian and English and should share release metadata where practical.
