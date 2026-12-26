# Release artifacts and manifest v1

[Русский](ru/RELEASE_ARTIFACTS.md) · [ADR 0003](adr/0003-release-infrastructure.md)

Kanami v0.2.0 supports Debian 13 amd64, systemd, CPython 3.13 and PostgreSQL 17.
Installer v2 and Docker-first are suspended. F-04.B, F-04.C and F-04.D are
integrated in `beta`; the release-infrastructure baseline is
`3fd4aad62228ac7432798c7e2957d00302108757`. Formal release-infrastructure
acceptance remains open.

## Engineering build

In Debian 13 amd64, use CPython 3.13 with pip and an existing uv installation.
Run the builder with an explicit full commit SHA. Use a fresh build venv and
a new output directory outside the checkout.

```sh
python3.13 -m venv "$BUILD_ENV"
UV_NO_INDEX=1 UV_FIND_LINKS="$BUILD_BACKEND_WHEELS" PYTHONPATH=src \
  "$BUILD_ENV/bin/python" scripts/build_release.py \
  --revision "$COMMIT_SHA" --output "$OUTPUT"
```

The builder reads an allowlisted Git snapshot. Uncommitted files cannot enter
it. `uv export --locked --offline --no-dev --no-emit-project` retains runtime
markers and hashes. Pip downloads compatible wheels only and verifies hashes.
Use `--find-links "$WHEELS"` for a predownloaded directory with index access
disabled. Missing compatible wheels terminate the build.

Keep the build backend wheel separate from runtime wheels. The builder uses an
isolated, offline PEP 517 build and requires a backend matching
`uv_build>=0.11.32,<0.12`. Supply an independently verified wheel such as
`uv-build==0.11.32` in `$BUILD_BACKEND_WHEELS`. Pin the frontend and the backend
wheel by version and SHA-256 in the F-04.D release environment. Validate the
exact artifact there before publication.

The builder verifies the completed output in a temporary sibling directory and
publishes it with one no-replace rename. Publication is atomic on the supported
filesystem. Crash durability is outside this contract.

The archive contains `wheelhouse/`, `requirements.lock`, `alembic.ini`,
`migrations/`, `LICENSE`, `LICENSE-MIT`, `NOTICE` and the supplemental
files listed in `NOTICE`. The application wheel carries `AGPL-3.0-only`,
the author and the three project-level license and notice files in wheel
metadata. Before extraction or installation, check the
downloaded archive or standalone application wheel against an expected SHA-256
obtained independently of that download and its accompanying inventory.
Use `sha256sum` and proceed only on an exact match. The check establishes
integrity against the expected digest. Authenticity uses the F-04.C owner
signature and provenance verification implemented with trusted local policy,
trust root and tools. Engineering inventory carries no release authorization.

In an isolated CPython 3.13 venv, install
`requirements.lock` with pip `--no-index --only-binary=:all: --require-hashes
--find-links wheelhouse`, then install the app wheel with `--no-index --no-deps`
and run `pip check`. Run Alembic from the extracted layout with a dedicated test
database. This procedure does not activate systemd.

SPDX 2.3 JSON describes the archive and the actual wheels it contains, including
version, identity and checksum. The application wheel declares `AGPL-3.0-only`.
The engineering SBOM preserves recognized SPDX declarations from dependency
wheel metadata and uses `NOASSERTION` when a declaration is unavailable or
unrecognized, and for all license conclusions. Third-party notices and
compatibility require a separate check of the exact distribution.
The engineering inventory records the source commit, app version, artifact
digests and source-tree Alembic target. Source compatibility remains unknown.
It has no release tag, authorization, Lifecycle or provenance claim.

See the [F-04.C trust contract](RELEASE_TRUST.md) for owner authorization,
provenance and installation boundaries.

## Corresponding Source and redistribution

- **Source distribution (§§4–5).** Include the license and applicable notices,
  keep the historical MIT grant for the material it covers, and identify
  modifications and their dates when §5 applies. Check the interactive notices
  required by §5(d), including its exception for existing interfaces.
- **Wheel or archive distribution (§6).** For public GitHub Releases, put a
  clear link beside the artifacts to equivalent, no-extra-charge access to the
  complete machine-readable Corresponding Source for the exact release commit.
  Include code, migrations, interface definitions and the scripts needed to
  build, install, run and modify the work. Check whether any incorporated
  components or Installation Information must also be supplied. The engineering
  wheelhouse is a different artifact from this source download. Check standalone
  wheel distribution as well as the release archive.
- **Network source offer (§13).** When a modified version is used over a network,
  offer its Corresponding Source prominently and at no charge to its remote
  users. Before operating the AGPL release, publish the exact source archive
  with all deployed modifications and verify anonymous download from both
  Discord `/help` and the Web Admin Dashboard. Set `KANAMI_SOURCE_URL` for both
  services. For a checkout or generic wheel, record and verify the actual
  installed commit for each process. For an engineering wheel, also verify the
  embedded commit against the build inventory. Repeat the check on upgrades or
  local modifications. Package versions and moving branch URLs cannot establish
  this correspondence. Exclude credentials, live configuration, data and
  private infrastructure. Use sanitized examples for required configuration.
- **Third-party redistribution.** Match the exact delivered wheels and embedded
  components to applicable terms and notices, including Apache-2.0 texts and
  upstream notices, MIT/BSD attribution and disclaimers, and the composite PSF
  notices and applicable change descriptions. Verify the supplemental notices
  listed in `NOTICE` against the actual candidate. Before redistributing the
  affected wheels, resolve the native Rust notice coverage in `pydantic-core`,
  the Sun/SoX source boundary in `audioop-lts`, the Unicode table terms in
  `idna`, and upstream terms and exceptions for the shipped `tzdata` tables.
  Cover development or non-target wheels if actually shipped. Audit the
  standalone Lifecycle binary and its dependency closure when that artifact
  exists. Complete an independent review of the final notices and SPDX data
  before publication.

## Full release manifest

The parser accepts UTF-8 JSON up to 256 KiB. External objects reject unknown
fields and all objects reject duplicate keys. Nested `metadata` follows the
[F-03 contract](RELEASE_METADATA.md). All fields listed below are required.

| Field | Contract |
| --- | --- |
| `manifest_version` | Integer 1. JSON booleans are excluded. |
| `metadata` | F-03 metadata v1. Canonical product identity, tag, commit and RU/EN notes appear here only. Publication date does not impose a midnight deadline. |
| `profiles` | One `debian13-amd64-systemd` profile, Linux/amd64, Debian 13, systemd, cp313, PostgreSQL 17. |
| `profiles[].database` | `from_heads` has 1–32 unique explicit revisions, `target_head` is explicit, revision IDs use 1–64 lowercase ASCII letters, digits or underscores. `app_rollback` is `requires_schema_match`, `unsupported` or null (unknown). If migration is expressly false, only the target head is permitted. |
| `artifacts` | Exactly `application` (wheelhouse), `lifecycle` (native_binary) and `sbom` (spdx_json). The first two use the profile ID. SBOM has a null profile. Unique names, positive integer sizes up to 4 GiB and lowercase SHA-256. Names use 1–128 lowercase ASCII letters, digits, dots, underscores and hyphens, start alphanumeric and exclude traversal and reserved manifest names. |
| `components.lifecycle` | Independent canonical version and `artifact_id` equal to `lifecycle`. |
| `build` | Repository and workflow identifiers, positive decimal run ID string (up to 20 digits), attempt 1–2³²−1, and a separate `provenance_bundle` filename/size/digest descriptor. The bundle cannot reuse a payload filename. Its positive size is limited to 16 MiB = 16777216 bytes: the exact boundary is accepted, 16 MiB + 1 byte is rejected, and the verifier shares this limit. Other payloads retain the separate 4 GiB limit. |

Serialization uses sorted keys, compact separators, UTF-8 and one final LF.
Within `metadata`, additional fields may contain only integer numbers in
`[-9007199254740991, 9007199254740991]`, including inside arrays and objects.
Fractional and exponent notation and non-finite values are rejected before
conversion. Booleans and null retain their JSON types. The standalone F-03
contract and the existing bounds of typed manifest and version fields still apply.
The immutable release identity binds the canonical version, tag and Git SHA
to the SHA-256 of the exact manifest bytes. A different verified manifest digest
for the same canonical version is an identity conflict, and changing published
content requires a new version. F-04.C verifies detached signatures over those
original bytes; signing a concrete release remains a separate owner-authorized
operation. Local verification of size and digest assumes a controlled build
directory without concurrent writers. U-03 acceptance requires no-follow
opening, verification of the opened regular file, consistent size and digest
checks, protection against concurrent substitution and safe staging and use of
the verified content.

## Integration status and pending release acceptance

### Already integrated into `beta`

The release-infrastructure baseline at
`3fd4aad62228ac7432798c7e2957d00302108757` includes F-04.B engineering build,
Manifest v1 structural parser and descriptor checks; F-04.C local owner
signature verification using Minisign against the local trust policy, GitHub
Artifact Attestations provenance verification against the pinned Sigstore trust
root and fail-closed verification results; and F-04.D tagged Release CI
preparation and owner publication handoff. Their presence does not verify or
authorize any particular release.

### Local correction candidate

The local cumulative correction candidate (F-04.R2.B, F-04.R3.B and current
parser-boundary corrections) adds strict Manifest v1-compatible tagged metadata
validation, the shared 16 MiB provenance bundle limit and explicit strict input
type and byte-size parser boundaries. These corrections are not part of the
integrated baseline and are not yet authorized for integration into `beta`;
they require independent review and separate integration approval.

### Future acceptance of a concrete signed release

Hosted GitHub Release CI acceptance remains open. Actual tagged Kanami
provenance remains open until an authorized hosted run and independent review.
Acceptance of a complete signed Manifest v1 for a concrete release remains
open. Lifecycle artifact integration remains future work. Owner-authorized
signing and publication remain future separate gates. Production deployment
remains unauthorized and separate. F-04 and U-05 are not formally accepted.
Offline signing applies only to the exact reviewed bytes of a concrete release
at the separately authorized signing checkpoint; the signature-verification
mechanism itself is already implemented in F-04.C.

## Deferred Lifecycle compatibility gate

F04R-06 remains OPEN — DEFERRED. It must be resolved before implementation of
the corresponding U-03/U-04 activation, installation and recovery paths begins.
The owner-approved contract must define:

- exact semantics of `from_heads`;
- alternatives versus the exact active Alembic head set;
- actual PostgreSQL/Alembic state mapping;
- running Lifecycle compatibility;
- supplied Lifecycle compatibility;
- unknown migration requirements;
- unknown rollback conditions;
- signed-contract evolution rules.

This gate does not choose `from_heads` semantics and does not change the
Manifest v1 schema, migrations, Lifecycle or rollback behavior. Unknown
compatibility remains fail-closed.

Authorization and host compatibility require separate checks. Unknown migration,
restart, backup and rollback requirements stay unknown. F-04.C provides trust
verification and F-04.D provides release preparation; U-03 adds activation. The
shared fixtures are synthetic.
