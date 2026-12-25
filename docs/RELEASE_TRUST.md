# Release trust v1

[Русская версия](ru/RELEASE_TRUST.md) · [Manifest v1](RELEASE_ARTIFACTS.md) · [ADR 0003](adr/0003-release-infrastructure.md)

F-04.C provides local verification for the Debian 13 amd64 systemd profile.
Forgejo remains the primary Git repository. The public GitHub mirror supplies
the approved build identity and distributes releases. A release must pass two
independent checks.

- **Owner authorization.** Minisign verifies the exact bytes of
  `release-manifest.json` against an active local owner key and its detached
  `release-manifest.json.minisig`. Whitespace, Unicode encoding, line endings and
  key order are significant. Both Minisign comment lines have no release-policy
  semantics.
- **Build provenance.** GitHub Artifact Attestations bind each payload digest
  to an approved GitHub Actions source and build. The verifier uses the local,
  independently provisioned Sigstore trust root. The verified certificate binds
  build identity, while the verified statement binds the payload.

Digests, names, tags, GitHub Release text or flags, Actions status, SPDX,
engineering inventory, HTTPS, compatibility declarations and raw JSON cannot
authorize a release. Treat the build environment and the publication channel as
separate from the owner signing environment. Release distribution can deliver
files but cannot provision trust. Local verification trusts the selected
executables, policy, trust root and clock. The future Rust Lifecycle must also
protect local state, stage verified files and separately authorize activation.

## Local policy and trust bootstrap

`policy_version` is integer 1. Policy JSON is UTF-8, max 64 KiB, with exactly
these fields and no duplicate object keys. Keep the approved policy and Sigstore
root outside the release directory in owner-controlled storage. The caller
must establish their origin and configure trusted absolute tool paths. Never
populate these inputs from release contents or from paths selected by them.

| Field | Contract |
| --- | --- |
| `product` | `kanami` |
| `provenance` | `repository` is the canonical, case-preserving GitHub `owner/repo`. `repository_id` is its immutable positive ID as a decimal string up to 20 digits. `workflow` is the exact path under `.github/workflows/`. `trigger` is `push` or `workflow_dispatch`. `trusted_root_sha256` pins the exact Sigstore root bytes as lowercase SHA-256. |
| `owner_keys` | 1–32 entries. Each has a canonical Base64 Ed25519 Minisign `public_key` without its comment, `key_id` as 16 lowercase hex digits (the little-endian wire ID rendered as a number), and `status` of `active` or `revoked`. IDs and key material are unique. The signature's key ID is a lookup hint. |
| `classifications` | Nonempty, unique subset of `stable`, `beta`, `rc`. |
| `freshness` | `checked_at` and `expires_at` are positive UTC Unix seconds up to 2⁵³−1, with `checked_at < expires_at`. Current means `checked_at <= now < expires_at`. `max_verification_age_seconds` is 1–86,400 with an exclusive upper age limit. |

Obtain the initial owner public key and immutable repository ID through an
independent owner-approved channel. Confirm the full key and ID before enabling
it. Obtain the public Sigstore roots through their authenticated distribution,
such as the official CLI's TUF-based `gh attestation trusted-root`. Review the
root, pin its downloaded bytes and record policy expiry after confirming current
revocation information. A still-current local snapshot cannot reveal revocation
or root replacement that happened after it was checked.

Keep encrypted offline key backups and verify recovery in the owner signing
environment. For rotation, deliver the new key and reviewed policy independently
and confirm receipt before using it. For revocation, mark the old key revoked
and refresh trusted copies. A revoked key cannot authorize a new installation,
even if historical signature mathematics still verify. For emergency recovery,
halt release acceptance, re-establish trust through the independent bootstrap
channel, revoke the compromised key and review affected release identities
before resuming. Signed release files can never make a policy update trusted.

## Verification and binding

The Python entry point `verify_release` takes the controlled asset directory,
local policy and root paths, absolute Minisign and GitHub CLI paths, and current
trusted Unix seconds. The command contracts were exercised with Minisign 0.12
and GitHub CLI 2.108.0. The adapter checks `gh --version` once before artifact
verification and accepts the tested 2.108.0 release. An absent or unsupported
CLI returns `verifier_unavailable`. Version output does not authenticate the
executable. Provision it independently and qualify any replacement.

1. Parse the policy, require current trust information and check input bounds.
2. Read at most 256 KiB of exact manifest bytes and a detached signature of at
   most 8 KiB. Check the key status and run Minisign verification with `-H`
   against the copied bytes. Only the prehashed Ed25519 Minisign format is supported.
3. Strictly parse manifest and metadata v1. The F-03 canonical SemVer subset,
   u64 core component bounds, canonical version/tag/classification agreement,
   exact source SHA and F-04.B metadata extension integer bounds are preserved.
   Check the declared build repository, workflow and classification against policy.
4. Check positive sizes and SHA-256 values for application, Lifecycle binary
   and standalone SPDX JSON. All three are required, with their v1 roles and
   profile restrictions. Check the signed bundle size and SHA-256 and the local
   root's policy-pinned digest before verification. Bundle and root limits are
   16 MiB and 256 KiB. Supply the trusted root as the official JSONL export
   with a final LF. A missing LF is rejected without changing the pinned bytes.
5. For each artifact the CLI verifies its bytes against a local Sigstore bundle
   and custom root. The bundle is JSONL with one Sigstore bundle per line.
   Attestations may cover one or several subjects. Require the exact signed
   filename and SHA-256 in a verified SLSA Build Provenance v1 subject.
6. Each artifact needs a verified result that matches its signed descriptor and
   satisfies **all** identity and transparency requirements. Check every
   declared subject name across all results that satisfy those requirements.
   Each SHA-256 binding must agree with the signed manifest, including bindings
   in results that do not match the current artifact. A record for another build
   cannot supply a binding. Only the CLI's verified results supply claims.
   Duplicate verified records and repeated subject names within one statement
   are rejected, even when identical. Distinct verified statements may repeat
   the same name and SHA-256. Extra distinct names and genuinely equal payload
   bytes are allowed.

| Verified evidence | Expected value |
| --- | --- |
| OIDC issuer | `https://token.actions.githubusercontent.com` |
| Source repository URI and immutable ID | `https://github.com/<repository>` and the policy's `repository_id` |
| Source ref and digest | `refs/tags/<metadata.tag>` and `metadata.git_sha` |
| Signer URI, SAN, build config URI | `https://github.com/<repository>/<workflow>@refs/tags/<metadata.tag>` |
| Signer and build config digests | `metadata.git_sha` |
| Run invocation URI | `https://github.com/<repository>/actions/runs/<build.run_id>/attempts/<build.attempt>` |
| Runner, trigger and repository visibility | GitHub-hosted, policy trigger, public at signing |
| Transparency | A verified log timestamp (`Tlog`) from the configured root, in addition to verifier-enforced certificate and signature validation |

The signer and build configuration match the same approved workflow and source
revision in v1. Reusable or cross-repository signers need a separate approved
contract. The workflow path and Git SHA come from the verified certificate.
Workflow-controlled predicate fields and bundle metadata are insufficient, even
if the statement itself is signed. A private-repository timestamp-only bundle
cannot satisfy the public transparency requirement. Offline checks cannot query
current repository state, revocation, the latest release or log consistency.
Changing a name or reusing a repository name does not bypass the numeric ID check.

Engineering output uses `engineering-inventory.json` and may omit Lifecycle,
signature and production provenance. It is for engineering checks only. The
manifest includes the bundle digest, so the final manifest cannot itself be a
required subject of that same bundle.

The asset directory must be controlled and free of concurrent writers. L-02 and
U-03 still require no-follow opening, verifying size and digest of the opened
file, defending against substitution, staging safely and using precisely
verified content. F-04.C performs no installation, extraction for activation,
service operation or migration.

## Release identity and U-01 discovery contract

The owner-approved F-04.R2 contract below applies to future U-01 discovery and
selection. It does not change the current release metadata selector or
verifier behavior.

- A release identity consists of the canonical version and the SHA-256 digest
  of the exact signed manifest bytes.
- The same canonical version and manifest digest are duplicates. Different
  cryptographically verified manifest digests for one canonical version are an
  identity conflict.
- Discovery checks conflicts before ranking and update selection. A conflicting
  version is excluded from automatic selection, independently of catalog
  processing order.
- Untrusted or unverified records cannot create an authoritative identity
  conflict by themselves. Identity confirmation requires cryptographically
  verified data under the current trust policy.
- Release notes, compatibility and migration metadata stay bound to those same
  verified manifest bytes. Changing published release content requires a new
  canonical version.
- Web Admin receives an explicit conflict status and blocking reason.
- Read-only discovery remains available without protected high-water: missing
  high-water does not block discovery or mean that no update exists, and
  discovered releases may be displayed with their actual verification level.
- Ordinary update installation remains blocked without protected high-water.
  The existing fail-closed `evaluate_update` behavior is unchanged.
- Trusted high-water cannot be created from an arbitrary digest, the installed
  package version, GitHub metadata or catalog data. Initial trusted state is
  created only by a separately authorized bootstrap transition under Lifecycle
  control when first initialization is reliably confirmed.
- Discovery, signature verification, full release verification, eligibility
  and installation authorization are distinct states. A partially checked
  release is never reported as fully verified when the current verifier
  requires the complete payload set.
- A catalog fetch failure does not advance the last successful fetch or
  verification time. A channel change neither resets nor lowers protected
  high-water.

### High-water initialization, loss and recovery

Absence of a protected high-water record never authorizes ordinary installation
or a new bootstrap by itself. These cases are distinct:

**A. Confirmed first initialization.** It is reliably confirmed that no
protected state was created previously. Ordinary update installation remains
blocked until a separately authorized Lifecycle bootstrap creates initial
trusted state from the approved trusted source.

**B. Previously initialized node with missing state.** The node previously had
protected high-water state, and that state was lost, deleted, corrupted or
absent after restoring an incomplete backup. Missing state is not permission for
a new bootstrap. Ordinary update installation remains blocked.

**C. Unknown initialization history.** It is not possible to reliably determine
whether protected state was created previously. Treat this as potential state
loss and fail closed.

For cases B and C, a separately authorized recovery process must preserve the
previously established trusted boundary. If that boundary cannot be reliably
restored or confirmed, ordinary update installation remains blocked. Trusted
high-water must not be reconstructed exclusively from the installed package
version, catalog metadata, an arbitrary discovered manifest, the current
channel, an unverified backup or the mere absence of a high-water record. The
concrete protected-storage mechanism is not designed here. The mechanism that
distinguishes confirmed first initialization from state loss must be agreed
before the corresponding Lifecycle or recovery implementation begins.

Future U-01 tests must cover order-independent duplicate and conflict handling;
rejection of conflicts created by unverified records; exclusion of a conflicting
version from automatic selection; metadata and notes bound to verified manifest
bytes; read-only discovery without high-water with an accurate verification
state; fail-closed `evaluate_update`; rejection of synthesized high-water
sources; separately authorized bootstrap only for confirmed first
initialization; state loss and unknown history remaining fail-closed and never
granting a fresh bootstrap; partial payloads never marked fully verified;
unchanged success timestamps after catalog failure; preserved high-water across
channel changes; and an explicit Web Admin conflict state and reason.

Future U-03 acceptance must verify that ordinary installation remains blocked
for missing, lost, corrupted or unknown-history high-water; only separately
authorized bootstrap for confirmed first initialization or separately authorized
recovery preserving the prior trusted boundary can unblock it; and the
first-initialization/state-loss distinction is agreed before implementation of
the corresponding Lifecycle paths.

Future U-04 recovery acceptance must distinguish confirmed first initialization
from incomplete-backup or corrupted state loss, require separately authorized
recovery that preserves the prior trusted boundary, reject reconstruction
exclusively from package version, catalog metadata, arbitrary manifest, current
channel, unverified backup or missing record, and keep installation blocked when
the boundary cannot be reliably restored or confirmed.

## Results and release eligibility

`VerificationResult.to_mapping()` returns JSON with `result_version: 1` and
`code`. An asset failure can include `artifact_id`. Only `verified` includes
`release` with `product`, `version`, `tag`, `classification`, `git_sha`,
`manifest_sha256`, `owner_key_id`, `policy_sha256`, `compatibility` and `verified_at` (UTC Unix
seconds at verification start). Errors expose no raw subprocess output.

| Group | Codes |
| --- | --- |
| Inputs and policy | `malformed_input`, `unsupported_schema`, `invalid_policy`, `untrusted_bootstrap`, `policy_mismatch`, `stale_trust_state` |
| Owner | `missing_signature`, `invalid_signature`, `untrusted_key`, `revoked_key` |
| Verifier | `verifier_unavailable`, `verifier_failure` |
| Artifacts | `artifact_missing`, `artifact_size_mismatch`, `artifact_digest_mismatch` |
| Provenance | `provenance_missing`, `provenance_digest_mismatch`, `invalid_provenance`, `provenance_subject_mismatch`, `provenance_identity_mismatch` |
| Success | `verified` |

A verifier rejection can occur before parsed claims are returned. The adapter
can give the finer identity or subject code only for claims it can check in a
verified result. Missing tools, timeouts and invalid output fail closed.

Ordinary updates require a protected local high-water mark with canonical
version and manifest digest, and current policy and verification evidence.
A different digest for the same version is an identity conflict. Stable accepts
stable, Beta accepts stable and beta, and Candidate accepts stable and rc.
Alpha has no user channel. Channel changes cannot permit automatic downgrade.
The existing `evaluate_update` signature is unchanged. It derives eligibility
from the verified result and requires the F-03 `compatible` declaration from
the same signed manifest bytes. Missing, `unknown` and `incompatible` declarations
return `compatibility_required`. Older in-process results constructed without
the added compatibility field default to `unknown`. The JSON result adds this
field to `release`. Host compatibility and authorization to install remain
separate requirements.
Discovery is planned every 24 hours. Before installation, a separate current
verification and an activation decision are mandatory. Initial deployment and
rollback require separate authorization. Discovery scheduling, protected state
persistence and rollback recovery belong to the update stages. A signed
`published_on` date is informational. Signature validity alone provides no
latest-version, replay, revocation freshness or activation guarantee.

The synthetic policy, test signature and update vectors in `tests/fixtures`
specify behavior without Python types. They use a test-only key and deliberately
untrusted example identities. The future Rust implementation must preserve the
schema, numeric bounds, exact-byte behavior and result meanings. The
Minisign and GitHub verifier tests use real cryptographic tools. Unit tests
that substitute verifier output exercise the adapter and policy only.

## F-04.D handoff

1. Reproducibly build the application archive, standalone SPDX JSON and
   Lifecycle binary for `debian13-amd64-systemd`. Pin build actions and the build
   frontend/backend and wheel inputs by approved versions and digests. Validate
   deployment profile, migrations, inventory, offline installation inputs and
   final payload sizes and SHA-256 values.
2. Select the owner-approved public repository ID, exact workflow and trigger.
   Build the exact tagged commit on a GitHub-hosted runner in that workflow and
   produce SHA-256 SLSA v1 provenance for all three final payloads. Scope
   `contents: read`, `id-token: write` and `attestations: write` to the required
   job. The release owner separately reviews workflow permissions. The signing
   key stays outside CI.
3. Verify the actual payloads and provenance before signing. Build the final
   manifest once with the approved identity, verified run and attempt, and
   exact bundle descriptor. On the owner-controlled signing host, review the
   manifest and verified digests, then manually sign those final bytes with
   `"$MINISIGN" -S -s "$OWNER_KEY" -m release-manifest.json -x release-manifest.json.minisig`.
   Confirm the active trusted public key and verify the resulting signature.
4. Compare the draft's downloaded assets with the verified bytes and rerun all
   checks from trusted local inputs. Verify real Kanami attestations, correct
   tag and prerelease status, release notes, and the repository's immutable
   release settings. Publication requires explicit owner approval after the
   gates pass. Release text is distribution metadata. Release CI does not
   authorize the owner signature, automatic publication or production deployment.
