"""Structural release validation and local asset checks. No trust decisions."""

import hashlib
import json
import re
import stat
from pathlib import Path

from discord_stats_bot.release_metadata import ReleaseMetadata
from discord_stats_bot.versioning import ProductVersion

MAX_MANIFEST = 256 * 1024
MAX_ASSET = 4 * 1024**3
MAX_PROVENANCE_BUNDLE = 16 * 1024**2
_MAX_METADATA_INTEGER = 2**53 - 1
PROFILE = {
    "id": "debian13-amd64-systemd",
    "os": "linux",
    "arch": "amd64",
    "distribution": "debian",
    "distribution_version": "13",
    "runtime": "systemd",
    "python_abi": "cp313",
    "postgresql_major": 17,
}
_TYPES = {
    "application": ("wheelhouse", PROFILE["id"]),
    "lifecycle": ("native_binary", PROFILE["id"]),
    "sbom": ("spdx_json", None),
}


class UnsupportedManifestSchema(ValueError):
    """An integer version identifies a manifest or metadata schema we do not support."""


def _fields(value: object, names: str) -> dict:
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise ValueError(f"Expected object with fields: {names}")
    return value


def _integer(value: object, maximum: int) -> None:
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"Expected an integer in 1..{maximum}")


def _match(value: object, pattern: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(pattern, value, re.ASCII):
        raise ValueError(f"Invalid identifier or value; expected {pattern}")


def _file(value: object) -> None:
    _match(value, r"[a-z0-9][a-z0-9._-]{0,127}")
    if (
        ".." in value
        or value.endswith(".")
        or value in {"release-manifest.json", "release-manifest.json.minisig"}
    ):
        raise ValueError("Unsafe or reserved asset filename")


def _asset(value: dict, maximum: int = MAX_ASSET) -> None:
    _file(value["filename"])
    _integer(value["size"], maximum)
    _match(value["sha256"], r"[0-9a-f]{64}")


def _validate(root: dict) -> None:
    if isinstance(root, dict):
        version = root.get("manifest_version")
        if type(version) is int and version != 1:
            raise UnsupportedManifestSchema("Unsupported manifest_version")
    _fields(root, "manifest_version metadata profiles artifacts components build")
    _integer(root["manifest_version"], 1)
    metadata = _validate_metadata(root["metadata"])
    profiles = root["profiles"]
    if not isinstance(profiles, list) or len(profiles) != 1:
        raise ValueError("Exactly one deployment profile is supported")
    profile = _fields(profiles[0], " ".join(PROFILE) + " database")
    for key, expected in PROFILE.items():
        if type(profile[key]) is not type(expected) or profile[key] != expected:
            raise ValueError("Unsupported deployment profile")
    db = _fields(profile["database"], "from_heads target_head app_rollback")
    _match(db["target_head"], r"[a-z0-9_]{1,64}")
    heads = db["from_heads"]
    if not isinstance(heads, list) or not 1 <= len(heads) <= 32:
        raise ValueError("Expected 1..32 explicitly declared source heads")
    for head in heads:
        _match(head, r"[a-z0-9_]{1,64}")
    if len(set(heads)) != len(heads):
        raise ValueError("Duplicate source head")
    if db["app_rollback"] not in ("requires_schema_match", "unsupported", None):
        raise ValueError("Unsupported application rollback policy")
    if metadata.migration_required is False and heads != [db["target_head"]]:
        raise ValueError("Migration-free release must require its target head")
    assets = root["artifacts"]
    if not isinstance(assets, list) or len(assets) != len(_TYPES):
        raise ValueError("Expected application, lifecycle and SBOM assets")
    ids = set()
    filenames = set()
    for item in assets:
        asset = _fields(item, "id type profile filename size sha256")
        _asset(asset)
        _match(asset["id"], r"[a-z]{1,32}")
        if _TYPES.get(asset["id"]) != (asset["type"], asset["profile"]):
            raise ValueError("Unsupported artifact role or profile")
        if asset["id"] in ids or asset["filename"] in filenames:
            raise ValueError("Duplicate artifact ID or filename")
        ids.add(asset["id"])
        filenames.add(asset["filename"])
    lifecycle = _fields(
        _fields(root["components"], "lifecycle")["lifecycle"], "version artifact_id"
    )
    ProductVersion.parse_semver(lifecycle["version"])
    if lifecycle["artifact_id"] != "lifecycle":
        raise ValueError("Invalid Lifecycle artifact reference")
    build = _fields(
        root["build"], "repository workflow run_id attempt provenance_bundle"
    )
    _match(build["repository"], r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
    _match(build["workflow"], r"\.github/workflows/[a-zA-Z0-9_-]{1,100}\.ya?ml")
    _match(build["run_id"], r"[1-9][0-9]{0,19}")
    _integer(build["attempt"], 2**32 - 1)
    provenance = _fields(build["provenance_bundle"], "filename size sha256")
    _asset(provenance, MAX_PROVENANCE_BUNDLE)
    if provenance["filename"] in filenames:
        raise ValueError("Conflicting provenance filename")


def _validate_metadata(value: object) -> ReleaseMetadata:
    if isinstance(value, dict):
        metadata_version = value.get("schema_version")
        if type(metadata_version) is int and metadata_version != 1:
            raise UnsupportedManifestSchema(
                "Unsupported release metadata schema_version"
            )
    metadata = ReleaseMetadata.from_mapping(value)
    _check_metadata_integers(value)
    return metadata


def _check_metadata_integers(value: object) -> None:
    # F-03's only numeric field is its separately validated schema version.
    if type(value) is int and abs(value) > _MAX_METADATA_INTEGER:
        raise ValueError(
            "Metadata extension integers must be in the safe integer range"
        )
    if isinstance(value, dict):
        for item in value.values():
            _check_metadata_integers(item)
    elif isinstance(value, list):
        for item in value:
            _check_metadata_integers(item)


def _unique(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def _loads_strict(data: bytes | str) -> object:
    if type(data) is bytes:
        text = data.decode("utf-8")
    elif type(data) is str:
        text = data
    else:
        raise ValueError("JSON input must be bytes or str")
    return json.loads(
        text,
        object_pairs_hook=_unique,
        parse_constant=_reject_constant,
        parse_float=_reject_constant,
    )


def parse_manifest_metadata(data: bytes | str) -> ReleaseMetadata:
    """Parse metadata with the Manifest v1 JSON and extension rules."""
    if type(data) is not bytes and type(data) is not str:
        raise ValueError("Metadata input must be bytes or str")
    try:
        value = _loads_strict(data)
        metadata = _validate_metadata(value)
        # Enforce encodable Unicode, including in metadata extensions.
        _json_bytes(value)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid metadata encoding or nesting") from exc
    return metadata


def parse_manifest(data: bytes) -> dict:
    """Return a detached JSON value after structural validation."""
    if type(data) is not bytes:
        raise ValueError("Manifest input must be bytes")
    if len(data) > MAX_MANIFEST:
        raise ValueError("Manifest exceeds the size limit")
    try:
        root = _loads_strict(data)
        _validate(root)
        # Enforce encodable Unicode, including in metadata extensions.
        _json_bytes(root)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid manifest encoding or nesting") from exc
    return root


def _json_bytes(value: dict) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def serialize_manifest(value: dict) -> bytes:
    data = _json_bytes(value)
    parse_manifest(data)
    return data


def describe_file(path: Path) -> dict:
    """Describe a regular file in a controlled directory without concurrent writers."""
    _file(path.name)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular asset file")
    _integer(info.st_size, MAX_ASSET)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"filename": path.name, "size": info.st_size, "sha256": digest}


def verify_local_asset(directory: Path, descriptor: dict) -> None:
    _asset(descriptor)
    actual = describe_file(directory / descriptor["filename"])
    if any(actual[key] != descriptor[key] for key in actual):
        raise ValueError("Local asset size or digest mismatch")
