# Release artifacts and manifest v1

[Русский](ru/RELEASE_ARTIFACTS.md) · [ADR 0003](adr/0003-release-infrastructure.md)

Kanami v0.2.0 supports Debian 13 amd64, systemd, CPython 3.13 and PostgreSQL 17.
Installer v2 and Docker-first are suspended. F-04.B is a local candidate.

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
`migrations/` and `LICENSE`. Before extraction or installation, check the
downloaded archive or standalone application wheel against an expected SHA-256
obtained independently of that download and its accompanying inventory.
Use `sha256sum` and proceed only on an exact match. The check establishes
integrity against the expected digest. Authenticity requires the planned
F-04.C signature and provenance verification. Engineering inventory carries
no release authorization.

In an isolated CPython 3.13 venv, install
`requirements.lock` with pip `--no-index --only-binary=:all: --require-hashes
--find-links wheelhouse`, then install the app wheel with `--no-index --no-deps`
and run `pip check`. Run Alembic from the extracted layout with a dedicated test
database. This procedure does not activate systemd.

SPDX 2.3 JSON describes the archive and the actual wheels it contains, including
version, identity and checksum. Unconfirmed licenses use `NOASSERTION`.
The engineering inventory records the source commit, app version, artifact
digests and source-tree Alembic target. Source compatibility remains unknown.
It has no release tag, authorization, Lifecycle or provenance claim.

See the [F-04.C trust contract](RELEASE_TRUST.md) for owner authorization,
provenance and installation boundaries.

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
| `build` | Repository and workflow identifiers, positive decimal run ID string (up to 20 digits), attempt 1–2³²−1, and a separate `provenance_bundle` filename/size/digest descriptor. The bundle cannot reuse a payload filename. |

Serialization uses sorted keys, compact separators, UTF-8 and one final LF.
Within `metadata`, additional fields may contain only integer numbers in
`[-9007199254740991, 9007199254740991]`, including inside arrays and objects.
Fractional and exponent notation and non-finite values are rejected before
conversion. Booleans and null retain their JSON types. The standalone F-03
contract and the existing bounds of typed manifest and version fields still apply.
The immutable release identity binds the canonical version, tag and Git SHA
to the SHA-256 of the exact manifest bytes. Future detached signing covers
those original bytes. Local verification of size and digest assumes a
controlled build directory without concurrent writers. U-03 acceptance requires
no-follow opening, verification of the opened regular file, consistent size
and digest checks, protection against concurrent substitution and safe staging
and use of the verified content.

Authorization and host compatibility require separate checks. Unknown migration,
restart, backup and rollback requirements stay unknown. F-04.C/F-04.D add trust
and release gates. U-03 adds activation. The shared fixtures are synthetic.
