import json
from pathlib import Path

import pytest

from discord_stats_bot.release_manifest import (
    MAX_ASSET,
    MAX_MANIFEST,
    MAX_PROVENANCE_BUNDLE,
    describe_file,
    parse_manifest,
    parse_manifest_metadata,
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


def stable_metadata_with_extension(extension: str) -> str:
    metadata = json.loads(example("stable"))["metadata"]
    raw = json.dumps(metadata, ensure_ascii=False)
    return raw.replace(
        '{"synthetic_numeric_extensions"',
        '{"extension": ' + extension + ', "synthetic_numeric_extensions"',
        1,
    )


def stable_metadata_with_raw_number(number: str) -> str:
    return stable_metadata_with_extension('{"nested": [true, null, ' + number + "]}")


def test_metadata_parser_accepts_manifest_compatible_extensions():
    metadata = json.loads(example("stable"))["metadata"]
    release = parse_manifest_metadata(json.dumps(metadata))
    assert str(release.version) == "0.2.0"
    assert metadata["synthetic_numeric_extensions"] == {
        "bounds": [2**53 - 1, [-(2**53 - 1), 0, True, None]]
    }
    assert (
        parse_manifest_metadata(stable_metadata_with_raw_number(str(2**53 - 1))).version
        == release.version
    )


def test_metadata_parser_accepts_strict_utf8_bytes_and_str():
    metadata = json.loads(example("stable"))["metadata"]
    raw = json.dumps(metadata, ensure_ascii=False)
    assert parse_manifest_metadata(raw.encode("utf-8")) == parse_manifest_metadata(raw)


@pytest.mark.parametrize(
    "encoding",
    ["utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"],
)
def test_metadata_parser_rejects_non_utf8_encodings(encoding):
    raw = json.dumps(json.loads(example("stable"))["metadata"], ensure_ascii=False)
    with pytest.raises(ValueError):
        parse_manifest_metadata(raw.encode(encoding))


def test_metadata_parser_rejects_utf8_bom_and_invalid_utf8():
    raw = json.dumps(json.loads(example("stable"))["metadata"], ensure_ascii=False)
    with pytest.raises(ValueError):
        parse_manifest_metadata(b"\xef\xbb\xbf" + raw.encode("utf-8"))
    with pytest.raises(ValueError):
        parse_manifest_metadata("\ufeff" + raw)
    with pytest.raises(ValueError):
        parse_manifest_metadata(b"\xff\xfe")
    with pytest.raises(ValueError):
        parse_manifest_metadata(raw.encode("utf-8") + b"\xff")


def test_metadata_and_manifest_parsers_reject_same_non_utf8_inputs():
    metadata = json.dumps(json.loads(example("stable"))["metadata"], ensure_ascii=False)
    manifest = example("stable").decode("utf-8")
    variants = {
        "utf-8-bom": lambda raw: b"\xef\xbb\xbf" + raw.encode("utf-8"),
        "utf-16-le": lambda raw: raw.encode("utf-16-le"),
        "utf-16-be": lambda raw: raw.encode("utf-16-be"),
        "utf-32-le": lambda raw: raw.encode("utf-32-le"),
        "utf-32-be": lambda raw: raw.encode("utf-32-be"),
        "invalid-utf8": lambda raw: raw.encode("utf-8") + b"\xff",
    }
    for transform in variants.values():
        with pytest.raises(ValueError):
            parse_manifest_metadata(transform(metadata))
        with pytest.raises(ValueError):
            parse_manifest(transform(manifest))


def test_metadata_and_manifest_reject_bytearray_and_memoryview_encodings():
    metadata = json.dumps(json.loads(example("stable"))["metadata"], ensure_ascii=False)
    manifest = example("stable").decode("utf-8")
    variants = (
        lambda raw: b"\xef\xbb\xbf" + raw.encode("utf-8"),
        lambda raw: raw.encode("utf-16-le"),
        lambda raw: raw.encode("utf-16-be"),
        lambda raw: raw.encode("utf-32-le"),
        lambda raw: raw.encode("utf-32-be"),
    )
    for transform in variants:
        for parser, raw in (
            (parse_manifest_metadata, metadata),
            (parse_manifest, manifest),
        ):
            encoded = transform(raw)
            with pytest.raises(ValueError):
                parser(bytearray(encoded))
            with pytest.raises(ValueError):
                parser(memoryview(encoded))


def canonical_manifest_bytes(manifest):
    return (
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def manifest_with_byte_size(size, fill="a"):
    manifest = parse_manifest(example("stable"))
    manifest["metadata"]["controlled_padding"] = ""
    base_size = len(canonical_manifest_bytes(manifest))
    extra = size - base_size
    assert extra >= 0
    fill_size = len(fill.encode("utf-8"))
    count, remainder = divmod(extra, fill_size)
    manifest["metadata"]["controlled_padding"] = fill * count + "a" * remainder
    data = canonical_manifest_bytes(manifest)
    assert len(data) == size
    return manifest, data


def test_manifest_api_supported_and_unsupported_input_types():
    data = example("stable")
    metadata = json.dumps(json.loads(data)["metadata"], ensure_ascii=False).encode(
        "utf-8"
    )
    assert parse_manifest(data)
    assert parse_manifest_metadata(metadata)
    assert parse_manifest_metadata(metadata.decode("utf-8"))
    invalid_manifest_inputs = [
        data.decode("utf-8"),
        bytearray(data),
        memoryview(data),
        None,
        1,
        True,
        {},
        [],
    ]
    for value in invalid_manifest_inputs:
        with pytest.raises(ValueError):
            parse_manifest(value)
    invalid_metadata_inputs = [
        bytearray(metadata),
        memoryview(metadata),
        None,
        1,
        True,
        {},
        [],
    ]
    for value in invalid_metadata_inputs:
        with pytest.raises(ValueError):
            parse_manifest_metadata(value)


def test_manifest_byte_size_limit_uses_original_bytes():
    assert MAX_MANIFEST == 262144
    _, accepted = manifest_with_byte_size(262144)
    assert len(accepted) == 262144
    parsed = parse_manifest(accepted)
    assert parsed["metadata"]["controlled_padding"].startswith("a")
    _, rejected = manifest_with_byte_size(262145)
    assert len(rejected) == 262145
    with pytest.raises(ValueError, match="size limit"):
        parse_manifest(rejected)


def test_manifest_byte_size_limit_multibyte_unicode():
    for size in (262144, 262145):
        _, data = manifest_with_byte_size(size, "😀")
        raw = data.decode("utf-8")
        assert len(raw) < 262144
        if size == 262144:
            parsed = parse_manifest(data)
            assert parsed["metadata"]["controlled_padding"].startswith("😀")
        else:
            with pytest.raises(ValueError, match="size limit"):
                parse_manifest(data)


def test_manifest_api_rejects_str_even_when_character_count_is_below_limit():
    valid = example("stable").decode("utf-8")
    with pytest.raises(ValueError, match="bytes"):
        parse_manifest(valid)
    _, oversized = manifest_with_byte_size(262145, "😀")
    oversized_str = oversized.decode("utf-8")
    assert len(oversized_str) < 262144
    with pytest.raises(ValueError, match="bytes"):
        parse_manifest(oversized_str)


def test_metadata_parser_rejects_lone_surrogate_scalars():
    raw_inputs = [
        stable_metadata_with_extension('{"\\ud800": "value"}'),
        stable_metadata_with_extension('{"key": "\\ud800"}'),
    ]
    for raw in raw_inputs:
        with pytest.raises(ValueError):
            parse_manifest_metadata(raw)
        with pytest.raises(ValueError):
            parse_manifest_metadata(raw.encode("utf-8"))


@pytest.mark.parametrize("number", INVALID["invalid_metadata_numbers"])
def test_metadata_parser_rejects_manifest_incompatible_numbers(number):
    with pytest.raises(ValueError):
        parse_manifest_metadata(stable_metadata_with_raw_number(number))


@pytest.mark.parametrize(
    ("size", "accepted"),
    [
        (0, False),
        (16_777_215, True),
        (16_777_216, True),
        (16_777_217, False),
    ],
)
def test_manifest_provenance_bundle_size_boundary(size, accepted):
    manifest = parse_manifest(example("stable"))
    manifest["build"]["provenance_bundle"]["size"] = size
    if accepted:
        parsed = parse_manifest(serialize_manifest(manifest))
        assert parsed["build"]["provenance_bundle"]["size"] == size
    else:
        with pytest.raises(ValueError, match="integer"):
            serialize_manifest(manifest)


def test_manifest_limits_match_absolute_values_and_payload_boundaries():
    assert MAX_PROVENANCE_BUNDLE == 16_777_216
    assert MAX_ASSET == 4_294_967_296
    manifest = parse_manifest(example("stable"))
    manifest["artifacts"][0]["size"] = 4_294_967_296
    assert (
        parse_manifest(serialize_manifest(manifest))["artifacts"][0]["size"]
        == 4_294_967_296
    )
    manifest["artifacts"][0]["size"] = 4_294_967_297
    with pytest.raises(ValueError, match="integer"):
        serialize_manifest(manifest)
