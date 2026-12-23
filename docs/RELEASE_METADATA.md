# Versions and release metadata

English · [Русский](ru/RELEASE_METADATA.md)

## Product version

`[project].version` in `pyproject.toml` is the canonical source. The project
entry in `uv.lock` records the same version. At runtime, `installed_version()`
reads the `discord-stats-bot` distribution metadata and returns a product
version. This works with an installed wheel and with the editable install from
`uv sync --locked`. A source-only import without package metadata reports a
missing distribution when the accessor is called.

| Stage | Public SemVer / Cargo | Python package | Git tag |
| --- | --- | --- | --- |
| Stable | `0.2.0` | `0.2.0` | `v0.2.0` |
| Alpha | `0.2.0-alpha.1` | `0.2.0a1` | `v0.2.0-alpha.1` |
| Beta | `0.2.0-beta.1` | `0.2.0b1` | `v0.2.0-beta.1` |
| Candidate | `0.2.0-rc.1` | `0.2.0rc1` | `v0.2.0-rc.1` |

The supported subset has three decimal components, each in
`0..18446744073709551615` (Rust `u64`), and an optional numbered alpha, beta, or
rc. The prerelease sequence is a non-negative integer with no `u64` limit. Leading zeroes, build metadata, Python epochs,
dev/post/local forms, implicit numbers, and noncanonical spelling are rejected.
A tag uses the literal `v` prefix. Compare components and prerelease numbers
numerically, then order stages alpha → beta → rc → stable for a given core
version. Equal versions represent the same product version.

Development builds retain the last approved package version and are identified
by their exact Git SHA. For the planned `0.2.0`, assign package and tag versions
only after separate approval: optional internal `alpha.1`, then numbered
`beta.1`, `rc.1`, and stable, increasing the number for each new prerelease
within its stage. Alpha has no automatic channel. The current package stays at
`0.1.0`. `0.2.0` and the follow-up `0.2.1` Discord Privacy Patch remain targets.
A version or tag name does not establish that a release was published.

The product and future Cargo component versions can evolve independently. This
contract introduces neither Cargo packages nor component version negotiation.

## Channels and release identity

| Selected channel | Eligible classifications |
| --- | --- |
| Stable (default) | `stable` |
| Beta | `stable`, `beta` |
| Candidate | `stable`, `rc` |

The selector returns the highest eligible version strictly newer than the
installed version. It requires validated metadata and an explicit
`compatible` declaration. Unknown or incompatible metadata yields no candidate
for that release. Conflicting eligible entries for one version are rejected.
Dates and branches do not affect selection. A result from this pure function
is a candidate for further verification. Installation requires separate
compatibility, artifact trust and administrator checks.

Keep the canonical version, its matching tag and the full source commit SHA
bound to one release. Reusing a published version or tag for different contents
is prohibited. The Git branch `beta`, the Beta channel and the `beta`
prerelease classification serve different purposes. F-04 will bind verifiable
artifacts and provenance to this identity. A moving branch HEAD cannot identify
an installed release.

## JSON contract v1

Use UTF-8 JSON. The shared [example fixture](../tests/fixtures/release_metadata_v1.example.json)
contains synthetic values and does not represent a published release.
`ReleaseMetadata.from_mapping()` validates the decoded object. Constructors
and `dataclasses.replace()` enforce the same invariants for the stored fields
of `ReleaseMetadata` and `ReleaseSummary`. The decoder copies highlights into
immutable tuples.

| Field | Contract |
| --- | --- |
| `schema_version`, `product` | Required. Integer `1` and string `kanami`. |
| `version`, `tag`, `classification` | Required. Canonical SemVer, matching tag, and `stable`, `alpha`, `beta` or `rc` matching the version. Channel eligibility is derived. |
| `git_sha`, `published_on` | Required. Full nonzero lowercase 40-hex Git SHA and publication date in `YYYY-MM-DD`. |
| `notes_url` | Required. Absolute HTTPS reference to detailed notes, without credentials. Every percent sign must be followed by two hexadecimal digits. The parser does not fetch it. |
| `summaries.en`, `summaries.ru` | Both required. Each has non-empty `title` and `summary`, and optional `highlights` as an array of non-empty strings. Omission means no highlights. |
| `compatibility` | Optional: `compatible`, `incompatible` or `unknown`. Omission and `null` mean unknown. A declaration by itself does not establish compatibility or trust. |
| `migration_required`, `restart_required`, `backup_required` | Optional: `true`, `false` or `null`. Omission and `null` mean unknown. |
| `rollback_limitations` | Optional non-empty technical note. Omission and `null` mean unknown; they confer no rollback permission. |

Required fields with invalid values are rejected. Extra fields are ignored in
v1 and cannot grant eligibility. F-04 defines artifact and trust fields,
provenance, signing and platform compatibility evaluation. This format neither
verifies the declared SHA against Git nor authorizes database changes.

## Two levels of release notes

- **Web Admin Update Summary.** Use a short localized title, summary and
  highlights. Cover important changes, fixes, limitations, warnings and
  required administrator actions. Overview will pair this with installed and
  candidate versions, channel, classification, compatibility, migration,
  restart, backup and rollback information.
- **Detailed Release Notes.** The linked Release or Pre-release page covers
  features, fixes, technical and compatibility changes, migrations, known
  limitations, upgrade and rollback instructions, and security notes where
  relevant. Web Admin can show the summary and link without loading this page.

Both levels use the same release identity and should be prepared from shared
release data. This contract provides data for the planned purple-accented
Hybrid Update Center (Overview, Releases, History and Settings). The current
Web Admin UI and runtime update behavior stay unchanged.

See the [release artifact contract](RELEASE_ARTIFACTS.md) for the enclosing
manifest and the local F-04.B builder.
