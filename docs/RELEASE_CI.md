# Release preparation CI

English · [Русский](ru/RELEASE_CI.md)

Before integration into `beta`, F-04.D completed local V1 verification and
independent R3 review. F-04.D is integrated in `beta` at
`3fd4aad62228ac7432798c7e2957d00302108757`. Feature CI run `51835949571` and
beta CI run `51836337600` succeeded. Ordinary CI does not confirm GitHub-hosted
Release CI. Independent review F-04.R completed with five MEDIUM and two LOW
findings; F-04.R2 is in progress and requires independent review. Formal
acceptance of the release infrastructure remains open. The workflow prepares
engineering artifacts for `debian13-amd64-systemd`. The deployment profile uses
Debian 13 amd64, CPython 3.13, PostgreSQL 17 and systemd with separate Bot and
Web processes. The independent Rust Lifecycle component is required for a
complete release and is tracked under U-03.

## Workflow and inputs

Ordinary [CI](../.github/workflows/ci.yml) continues to run its branch and PR
checks. [Release preparation](../.github/workflows/release-ci.yml) runs only
through `workflow_dispatch` in the public GitHub mirror. Supply the complete
expected source SHA and select the canonical profile. The workflow verifies the
mirror name and immutable repository ID. Select the intended branch or exact
tag as the dispatch ref. Checkout uses the event commit (`github.sha`) and
leaves HEAD detached in a shallow repository. Before any repository code
runs, an inline bootstrap gate compares the approved SHA, event SHA, workflow
SHA and checked-out HEAD and validates the repository, trigger and workflow
identity. Tagged modes fetch only the exact canonical tag from the public
mirror. The gate resolves both lightweight and annotated tags to a commit
and rejects a missing tag or a tag that resolves to a different commit.
Fetching the tag does not change HEAD. Server-side tag protection is a
separate control for subsequent ref changes.

| Mode | Ref and input | Result |
| --- | --- | --- |
| `engineering` | `beta` or `feature/*` branch, with the expected SHA and empty metadata input. | Application archive, SPDX JSON and engineering inventory. |
| `tagged-provenance` | Owner dispatch on an exact canonical stable, beta or RC tag, with matching metadata and Python package version. Only the owner can rerun it. | Engineering payloads and genuine GitHub provenance for the archive and SPDX JSON when the remote run succeeds. |
| `prepare` | The same tag, owner and metadata checks. | Exit 2 and `{"status":"blocked","code":"missing_lifecycle"}` once the source identity is validated. CI stops before building or uploading release assets. |

For a tagged run supply the reviewed public [Release Metadata v1](RELEASE_METADATA.md)
JSON as a dispatch input. This permits metadata to name the SHA of the finalized
commit. Include the approved EN and RU summaries and detailed notes link. The
helper performs full source validation after the bootstrap gate, including
owner identity in tagged modes, F-03 version and metadata validation and the
package's PEP 440 version. Tagged preparation validates metadata with the same
strict Manifest v1-compatible JSON and extension rules as the manifest parser:
duplicate keys, fractional and exponent-form numbers, non-finite values and
extension integers outside `[-9007199254740991, 9007199254740991]` are rejected
before the gate succeeds, while unknown fields are preserved rather than
stripped. The standalone F-03 metadata contract remains unchanged. Dispatch
inputs, runs and artifacts in the public mirror should be treated as public
under the [Privacy Rules](DOCUMENTATION_PRIVACY.md).

## Build and verification

The build job has `contents: read`, checks out the event commit without
persisting credentials, checks Ruff and the lockfile, and runs the release
regression tests. It uses GitHub-hosted Ubuntu 24.04 with the official Python
`3.13.18-trixie` Linux/amd64 image pinned at
`sha256:4ca8423dfe2f83e052f303093f7276642b5a493bec8dbb9bf57df3630ef4e115`.
The image fixes CPython 3.13.18 and the venv pip 26.2.2. Container use is
limited to CI and disposable engineering checks. The host runner image can
change within its runner label.

[Toolchain bootstrap](../scripts/release_toolchain.sh) installs uv 0.13.15 in
a run-local venv and downloads the uv-build 0.11.32 wheel separately. Both
wheels come from PyPI over TLS and pip requires the pinned Linux/amd64 wheel
SHA-256 values in the script. uv is the isolated PEP 517 frontend with
`--force-pep517`. The backend meets the declared range in
[pyproject.toml](../pyproject.toml). The build uses a fresh uv cache. The existing
builder takes the source from a Git allowlist and selects runtime wheels using
the exported uv.lock requirements and hashes. Deterministic archive
ordering, commit timestamps and fixed tools reduce variation. Registry
availability, host runner revisions, the set of compatible locked wheels and
attestation/signature issuance are independent inputs.

| Action | Version | Immutable revision |
| --- | --- | --- |
| [actions/checkout](https://github.com/actions/checkout/releases/tag/v7.0.1) | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| [actions/upload-artifact](https://github.com/actions/upload-artifact/releases/tag/v7.0.2) | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| [actions/attest](https://github.com/actions/attest/releases/tag/v4.2.2) | v4.2.2 | `1e69f48acb82d1966a394da916b4c1698aa569d6` |

The verifier checks inventory and payload sizes and SHA-256, exact tar members,
migrations and licensing files against the Git snapshot, application wheel
identity, wheel inventory and SPDX 2.3 output against the actual wheels. It
also checks PEP 639 `AGPL-3.0-only`, author, license files and their `RECORD`
entries, plus the wheel's embedded source commit. The SPDX document uses
the archive digest to bind it to the build. Unknown license data keeps the
builder's `NOASSERTION` representation. The job compares the archive lock
requirements to the source lock export, installs with pip `--no-index` and
hash checks in a fresh venv, then runs `pip check` and `alembic heads`. See
[Release artifacts and Manifest v1](RELEASE_ARTIFACTS.md) for the formats.

Source-tooling regressions exercise the builder and CI helper with the
checkout's `src` on their import path. Package regressions use the application
wheel copied out of the verified archive. The build rechecks its SHA-256
before offline installation into the locked dependency venv. The test runner
invokes that venv's Python directly in isolated mode, with pytest's
`importlib` mode, checkout conftest loading disabled and pytest's
`pythonpath` cleared. It checks the installed version, rejects editable
installation, loads both console entry points and verifies that application
modules resolve to files recorded in the wheel installation.

The upload name includes source SHA, run ID and attempt. Retention is seven
days and overwrite is disabled. Save approved evidence independently before
expiry. The inventory, Actions archive and checksum file can help detect
transfer corruption. Use separately obtained digests and trusted provenance
to authenticate downloaded bytes. Assess the contents and sizes before any
extraction. Run installations and migrations in disposable test environments.

## Tagged provenance and complete release

Only the `attest` job receives `id-token: write` and `attestations: write`.
Artifact metadata storage records and registry uploads are disabled. The job
uses the verified SHA-256 outputs from the successful build in the same run
and attempt. Before attestation, it requires the producer's attempt, run ID and
source SHA to match the current job exactly. GitHub can retain build outputs
when **Re-run failed jobs** reruns only the attestation job. The attempt check
rejects those old outputs before the attestation action runs or writes a bundle.
Recover with **Re-run all jobs** or a new approved dispatch. The job runs
directly in `.github/workflows/release-ci.yml`. It
attests two exact filenames with SHA-256 SLSA build provenance v1 and stores
the action's unmodified Sigstore bundle as one JSONL record. The bundle and
checksum list use a separate Actions artifact with the same retention. The
GitHub attestation record is separate from Actions retention.

The [F-04.C policy](RELEASE_TRUST.md) must trust the canonical mirror
`lDiestrol/kanami` (ID `1352779413`), this exact workflow path and
`workflow_dispatch` for the acceptance run. Check the exact tag ref, source
and workflow SHA, GitHub-hosted runner, public repository, run ID and attempt,
OIDC issuer, approved trust root and transparency evidence. Check each
verified subject name and SHA-256. A complete run will have to include the real
Lifecycle executable as a third subject under that same build identity.
The current tagged mode covers the two engineering subjects only.

Build the future Manifest v1 from the verified application, Lifecycle and
SPDX descriptors plus the separate bundle descriptor after provenance exists.
Use the approved deployment profile and database compatibility, Lifecycle
version, build identity and original F-03 metadata. Provenance covers the
payloads before the manifest exists. The manifest binds the bundle bytes and
the owner signature binds the final manifest bytes. Keep unknown compatibility
non-authorizing under the accepted policy. The present `prepare` gate always
blocks pending Lifecycle integration. There is no signing, GitHub Release
creation, asset publication or deployment step in CI.

## Acceptance and promotion order

The following sequence is ordered. Each owner authorization is separate, and
passing one step does not authorize the next.

### 1. U-05.A — Local Acceptance

- complete the agreed U-01–U-05 implementation;
- pass local and isolated integration scenarios;
- verify installation and recovery;
- complete independent review;
- have no blocking local defects;
- maintain an explicit register of remaining hosted gates.

### 2. Source Promotion Gate

- require separate owner authorization to promote accepted source `beta` →
  `main`;
- promotion is not authorization for release publication or production
  deployment.

### 3. U-05.B — Hosted Acceptance begins

- register and run the real GitHub Release CI;
- verify hosted runner bootstrap and ownership;
- verify actual tagged Kanami provenance;
- observe actual run/attempt and rerun behavior;
- build artifacts and independently verify artifact IDs, bytes, digests and
  claims;
- verify the complete Lifecycle artifact;
- prepare the complete Manifest v1.

### 4. Owner-authorized offline signing checkpoint (inside U-05.B)

- require separate owner authorization to sign the exact reviewed artifact set;
- verify identity and checksums before signing;
- sign only the exact reviewed Manifest v1 bytes with the owner-controlled
  offline key;
- any change to the signed bytes requires renewed verification and new signing
  authorization;
- offline signing is not authorization for publication.

### 5. U-05.B — Signed Release Verification

- verify the exact signed Manifest bytes;
- verify the complete artifact set;
- verify signature, provenance, sizes, digests and claims;
- complete hosted acceptance only after all mandatory checks pass;
- do not replace the previously reviewed set with different artifacts.

### 6. Release Publication Gate

- close all blocking release findings;
- complete the Corresponding Source and dependency redistribution checks for
  the exact release, including public source access next to the artifacts;
- require separate owner authorization to prepare the release draft and publish
  it according to the existing policy;
- independently re-verify the downloaded draft before publication;
- confirm identity matches the previously accepted signed set;
- publication requires its own explicit owner authorization.

### 7. Production Deployment Gate

- require separate acceptance of installation and recovery;
- verify the applicable network source offer from Discord and Web Admin
  against the actually deployed source;
- require separate owner authorization;
- keep automatic production deployment disabled; hosted acceptance is not
  authorization for production deployment.

Ordinary CI and the successful feature and beta runs do not establish hosted
Release CI acceptance. Hosted Release CI, F-04 and U-05 are not formally
accepted by F-04.R2. No real signing, tag, draft or publication operation is
performed here.

## Owner checks and publication

1. Obtain the exact run and attempt's artifacts. Compare sizes and hashes
   independently and verify the actual GitHub provenance against the
   approved local policy and trust root.
2. Once a complete release is supported, review the exact Manifest v1 bytes
   and complete asset set. Confirm compatibility, release notes, channel and
   the immutable version/tag/SHA association.
3. At the owner-authorized offline signing checkpoint inside U-05.B, sign those
   exact bytes offline with the separately held owner key using the
   [Minisign procedure](RELEASE_TRUST.md#f-04d-handoff). This signing
   authorization is not publication authorization. Verify the detached
   signature and rerun F-04.C `verify_release` on the signed set against
   trusted local inputs to close U-05.B. Store the exact bytes that passed
   verification.
4. Before authorizing a draft, check the exact tag and peeled commit on both
   Git servers and read all matching releases, including drafts accessible
   to the owner. Block on an unavailable check, conflicting tag or version,
   or preexisting release with different assets. An identical previously
   approved asset set may be audited without uploading it again. Reserve
   the identity for one source SHA and one set of payloads. Treat a rerun's
   output as separate evidence until the owner has selected a single set.
5. After separate draft approval, download the draft assets independently
   and compare the exact names, sizes and digests against the approved set.
   Rerun signed release verification. Gate publication on the expected tag
   and Stable or Pre-release state, bilingual notes, complete assets,
   supported compatibility and explicit owner approval for those bytes.
   Stop on any missing or changed asset or invalid proof.

The workflow checks source and attempt identities and uses non-overwriting
Actions uploads. GitHub tag protection and immutable releases, where
configured, separately enforce server-side controls. Verify their actual
settings before publication. Keep the approved release ledger and block
replacement of a published identity even when repository settings permit it.

## Remote acceptance

1. Local V1 verification and independent R3 review were completed for the
   candidate before integration into `beta` on Forgejo, the primary repository,
   at `3fd4aad62228ac7432798c7e2957d00302108757`. Confirm mirroring to GitHub.
   Development of v0.2.0 continues in `beta`. `main` remains the GitHub default
   branch and receives the workflow only through the separately approved
   promotion after the U-05.A scope is complete. The approved plan excludes an
   interim registration PR. GitHub requires the workflow on the default branch
   for dispatch. Confirm registration after promotion. Ordinary feature and beta
   CI success does not confirm hosted Release CI.
2. With separate dispatch authorization, run `engineering` on an eligible
   approved branch and exact SHA. Verify checkout, container workspace ownership,
   `git rev-parse` and the bootstrap source gate on the actual GitHub runner.
   If Git reports dubious ownership, assess a `safe.directory` entry scoped
   to the job workspace. Record the workflow, run, attempt, quality checks,
   artifact IDs and independent payload verification.
3. With authorization for tag creation, mirroring, owner dispatch and
   attestation issuance, use a real approved canonical tag of matching
   package version. Run `tagged-provenance` for the tag. This can exercise
   genuine tagged Kanami provenance without creating a GitHub Release or
   authorizing installation. Reserve the tag for that real release identity
   and coordinate its use with Lifecycle availability before allocating a
   final release version. Verify actual GitHub partial and full rerun behavior,
   including rejection of reused build outputs and matching artifact attempts.
4. Download the two evidence artifacts from the recorded attempt. Use the
   [approved GitHub CLI](RELEASE_TRUST.md) with the pinned independent trust
   root to verify each actual subject against the JSONL bundle, then review the
   verified certificate and statement claims above. Retain the successful
   official CLI results and the evidence bytes. This establishes tagged
   provenance for two subjects. End-to-end F-04.C verification additionally
   requires Lifecycle provenance, a complete manifest, an owner signature and
   compatibility checks, which belong to a future separately approved run.
5. Sign, draft and publish only under the separate authorizations above.
   Remote engineering and provenance acceptance can precede those operations.
   Handle any new findings in a separate follow-up. Production deployment
   remains blocked until the required acceptance gates have passed.
