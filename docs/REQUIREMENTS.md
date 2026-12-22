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
| REQ-GIT-01 | `main` is the stable branch and `beta` is the permanent integration branch. Start `feature/*` and `fix/*` from `beta`, and `hotfix/*` from `main`. Synchronize released hotfixes back to `beta`. Preserve the deferred `feature/installer-v2` branch. | The branches exist. Verify protections and CI for both permanent branches separately. |
| REQ-GIT-02 | Work branches may include meaningful intermediate commits as needed for development, verification, and checkpoints. | Active policy within an authorized task. |
| REQ-GIT-03 | Promote a completed task to `beta` through Squash Merge, with one meaningful final commit. | Active policy. Verify during authorized promotion. |
| REQ-GIT-04 | Merging to `beta` and merging to `main` each require the owner's separate, explicit authorization. Development, merging, and publication are authorized independently. | Active policy. Reports and PRs identify which actions have been authorized. |
| REQ-GIT-05 | Automatic merges are prohibited. Passing tests, CI, or review do not grant the owner's authorization. | Active policy. Verify settings and branch protections separately. |
| REQ-GIT-06 | Preserve unfinished branches, worktrees, and local changes. Branch deletion, history rewriting, and force pushes require separate authorization. Worktrees may isolate work within granted permissions. | Active policy. Verify refs and the changes in existing checkouts. |
| REQ-GIT-07 | The final report includes the task name, work branch, baseline and final SHA, work commit count, summary, verification, limitations, risks, and recommended next action. | Active policy. List intermediate commits when necessary. |
| REQ-GIT-08 | Privacy rules apply to every commit, work branch, and PR. Squash Merge does not remove data from already published history. | Active policy. Review the entire range before publication. |
| REQ-GIT-09 | Preserve correct ancestry between the permanent branches. Using a Merge Commit for `beta → main` is proposed and requires final approval. | Active requirement. The promotion method and GitHub settings remain open. |

Within explicitly granted authority, an assistant may work on an isolated
branch, create intermediate commits, perform local checks, fix errors, and push
the work branch. Opening a PR, merging into each target branch, deleting work
branches, rewriting Git history, force pushing, publishing each Candidate, Beta,
or Stable release, changing repository settings, and deploying to production
each require separate authorization.

The intended flow starts with a work branch, local checks, CI, preparation of a
Test Candidate, and separately authorized publication and testing. This is
followed by an authorized PR and merge into `beta`, integration checks, and
separately authorized Beta publication. Promotion into `main` and Stable
publication again require separate authorization. The intended protections for
`main` and `beta` require PRs and mandatory CI checks and block force pushes
and uncontrolled deletion. Protections must support a single maintainer.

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
| REQ-REL-02 | Stable uses GitHub Release. Beta and Test Candidate use GitHub Pre-release. Release metadata sets the channel independently of the branch. Public versions follow SemVer and Python metadata is compatible with PEP 440. Lifecycle, the RPC API, and the release manifest schema are versioned separately. Published artifacts and their link to a tag and commit SHA are immutable. | Planned for F-03/F-04. Verify versions, channel assignment, and build identity. |
| REQ-REL-03 | Every release, including every Beta patch, has brief user-facing and detailed technical release notes in Russian and English. The summary covers additions, improvements, fixes, known limitations, significant changes, and whether a database migration is required. Technical notes include architecture, API, configuration, and schema changes, compatibility, update and rollback specifics, and links to PRs and documentation. Web Admin uses structured, verifiable metadata and aggregates changes from skipped versions. | Planned for F-03 and Web Admin Updates. The interface is currently Russian. The format supports additional locales. |
| REQ-ART-01 | The server installs trusted, prebuilt artifacts. A verifiable manifest ties together version, channel, SHA, tag, platforms, sizes, digests, compatibility, Lifecycle constraints, migrations, and release notes. Distribution includes an SBOM and provenance or attestation. Verify origin using an established cryptographic mechanism. The policy covers trust roots, rotation, revocation, builder identity, channel substitution, replay, and unauthorized downgrades. | Planned for F-04 and the Verifier. Choose the trust mechanism and distribution formats in a separate ADR, accounting for Docker-first and installer v2. |

## Lifecycle, updates, and operations

| ID | Requirement | Status and acceptance criteria |
| --- | --- | --- |
| REQ-LIFE-01 | Bot and Web Admin stay on Python. The independent Rust Lifecycle Service, Release Verifier, and Updater use a versioned, typed local RPC over a Unix socket, an unprivileged controller, and a minimal privileged helper where required. Web Admin must not get root, shell access, arbitrary commands or paths, arbitrary release sources, Docker socket access, or the ability to bypass trust or database compatibility checks. | Direction approved. The detailed contract and privilege boundaries require an ADR and an independent security review. |
| REQ-LIFE-02 | Lifecycle provides release verification, staging, activation, an operation journal, concurrency locks, retry handling, recovery after interruption or restart, compatible rollback, and a recovery CLI. | Planned. Acceptance includes failure scenarios and recovery from durable state. |
| REQ-UPD-01 | Stable and Beta are available in normal mode. Test Candidate is available only to authorized users in advanced mode, which is off by default. Trust and compatibility checks are mandatory in both modes. | Planned. Server-side checks enforce the role, channel, and mode independently of the UI. |
| REQ-UPD-02 | Check the catalog once a day and on manual request. Automatic installation is prohibited. Checking leaves Bot and Web Admin running. Catalog errors do not disrupt service. Web Admin shows the time of the last successful check. | Planned. Verify scheduled and manual checks and retention of the last successful result after failure. |
| REQ-UPD-03 | Update notifications appear only in Web Admin, with an unobtrusive indicator. Discord notifications are prohibited. | Planned. Verify that there is no Discord notification. |
| REQ-UPD-04 | Retention is configurable and defaults to three previous releases plus the current release. Cleanup protects the active release and releases needed for incomplete operations or recovery. Application rollback depends on database schema compatibility. | Planned. Verify retention and that incompatible rollback is blocked. |
| REQ-UPD-05 | Web Admin shows the current and available versions, current channel, notes and GitHub Release link, trust status, compatibility, migration requirement, size, operation status, and history. An authorized user starts installation and compatible rollback manually. Installation requires explicit permission to restart services for the update (“Разрешаю перезапуск сервисов для установки обновления”). The UI must not require a backup confirmation checkbox or refer to a specific virtualization system. | Planned. Verify operator scenarios and negative tests for access, repeated requests, and concurrent operations. |
| REQ-DB-01 | Block incompatible migrations until safe Backup & Recovery is available. Automatic PostgreSQL schema downgrade and restoration of an older database are prohibited. Application rollback and data recovery have separate compatibility conditions. | Design constraint. Verify refusal on an incompatible schema and recovery without data loss. |
| REQ-TEST-01 | Isolate unit tests and use a test environment for integration tests. Verify interrupted operations and rollback in disposable environments before deployment. Prohibit destructive tests in production, production Discord API access and credentials in automated tests, and concurrent collectors sharing production storage. Candidate or Beta smoke tests in production require the owner's separate authorization. | Active policy. Isolated acceptance and separate authorization are required before cutover. |
| REQ-BACKUP-01 | Built-in Backup & Recovery is a future stage. It covers PostgreSQL and configuration, configurable storage, integrity checking, retention, Web Admin, pre-update backups, and safe restoration. Operation must not require a particular hypervisor or external backup system. | Deferred to B-01–B-09. Acceptance includes verified restoration in an isolated environment. |
