import json
from pathlib import Path

import pytest

from discord_stats_bot.release_manifest import (
    MAX_MANIFEST,
    describe_file,
    parse_manifest,
    serialize_manifest,
    verify_local_asset,
)

FIXTURES = Path(__file__).parent / "fixtures"
INVALID = json.loads(
    (FIXTURES / "release_manifest_v1.invalid.examples.json").read_text()
)


def example(stage="prerelease"):
    return (FIXTURES / f"release_manifest_v1.{stage}.example.json").read_bytes()


@pytest.mark.parametrize("stage", ["prerelease", "stable"])
def test_manifest_round_trip(stage):
    parsed = parse_manifest(example(stage))
    encoded = serialize_manifest(parsed)
    assert encoded.endswith(b"\n")
    assert serialize_manifest(dict(reversed(parsed.items()))) == encoded
    assert parse_manifest(encoded) == parsed
    parsed["metadata"]["migration_required"] = None
    assert (
        parse_manifest(serialize_manifest(parsed))["metadata"]["migration_required"]
        is None
    )


@pytest.mark.parametrize(
    ("path", "value"),
    [(case["path"], case["value"]) for case in INVALID["invalid_fields"]],
)
def test_invalid_descriptors(path, value):
    data = json.loads((FIXTURES / INVALID["base"]).read_bytes())
    parent = data
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    with pytest.raises(ValueError):
        parse_manifest(json.dumps(data).encode())


@pytest.mark.parametrize(
    "data",
    [
        *(value.encode() for value in INVALID["invalid_json"]),
        example().replace(
            b'"product": "kanami"', b'"product": "kanami", "product": "kanami"'
        ),
        b"\xff",
        b" " * (MAX_MANIFEST + 1),
    ],
)
def test_invalid_json(data):
    with pytest.raises(ValueError):
        parse_manifest(data)


def test_incomplete_engineering_inventory_and_profiles():
    data = json.loads(example())
    data["profiles"] *= 2
    with pytest.raises(ValueError):
        serialize_manifest(data)
    with pytest.raises(ValueError):
        serialize_manifest({"kind": "kanami-engineering-inventory"})


def test_local_hash_size_missing_and_symlink(tmp_path):
    asset = tmp_path / "asset.whl"
    asset.write_bytes(b"abc")
    descriptor = describe_file(asset)
    assert descriptor == {
        "filename": "asset.whl",
        "size": 3,
        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    }
    verify_local_asset(tmp_path, descriptor)
    asset.write_bytes(b"abd")
    with pytest.raises(ValueError, match="digest"):
        verify_local_asset(tmp_path, descriptor)
    asset.unlink()
    with pytest.raises(FileNotFoundError):
        verify_local_asset(tmp_path, descriptor)
    asset.symlink_to("missing")
    with pytest.raises(ValueError, match="regular"):
        describe_file(asset)


@pytest.mark.parametrize("path", INVALID["missing_required_fields"])
def test_missing_required_field(path):
    manifest = json.loads((FIXTURES / INVALID["base"]).read_bytes())
    parent = manifest
    for key in path[:-1]:
        parent = parent[key]
    del parent[path[-1]]
    with pytest.raises(ValueError):
        serialize_manifest(manifest)


@pytest.mark.parametrize("number", INVALID["invalid_metadata_numbers"])
def test_reject_nested_metadata_numbers_when_parsing(number):
    raw = example().replace(
        b'"metadata": {',
        f'"metadata": {{"extension": {{"nested": [true, null, {number}] }},'.encode(),
        1,
    )
    with pytest.raises(ValueError):
        parse_manifest(raw)


@pytest.mark.parametrize("number", INVALID["invalid_metadata_numbers"])
def test_reject_nested_metadata_numbers_when_serializing(number):
    manifest = json.loads(example())
    manifest["metadata"]["extension"] = {"nested": [True, None, json.loads(number)]}
    with pytest.raises(ValueError):
        serialize_manifest(manifest)


def test_metadata_number_bounds_preserve_independent_version_range():
    manifest = parse_manifest(example("stable"))
    assert manifest["metadata"]["synthetic_numeric_extensions"] == {
        "bounds": [2**53 - 1, [-(2**53 - 1), 0, True, None]]
    }
    version = f"{2**64 - 1}.0.0"
    manifest["metadata"]["version"] = version
    manifest["metadata"]["tag"] = f"v{version}"
    manifest["components"]["lifecycle"]["version"] = version
    assert parse_manifest(serialize_manifest(manifest)) == manifest
