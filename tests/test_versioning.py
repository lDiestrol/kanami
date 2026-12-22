from importlib.metadata import PackageNotFoundError
from pathlib import Path
from tomllib import loads

import pytest

from discord_stats_bot import versioning
from discord_stats_bot.versioning import ProductVersion, installed_version


@pytest.mark.parametrize(
    ("semver", "pep440"),
    [
        ("0.2.0", "0.2.0"),
        ("0.2.0-alpha.1", "0.2.0a1"),
        ("0.2.0-beta.1", "0.2.0b1"),
        ("0.2.0-rc.1", "0.2.0rc1"),
        ("0.2.1", "0.2.1"),
        ("0.3.0", "0.3.0"),
        ("1.0.0", "1.0.0"),
        ("12.3.40-beta.0", "12.3.40b0"),
    ],
)
def test_version_round_trip(semver: str, pep440: str) -> None:
    version = ProductVersion.parse_semver(semver)
    assert str(version) == semver
    assert version.to_pep440() == pep440
    assert ProductVersion.parse_pep440(pep440) == version
    assert version.tag == f"v{semver}"


def test_version_ordering_uses_components_and_prerelease_precedence() -> None:
    versions = [
        "0.2.0-alpha.1",
        "0.2.0-beta.1",
        "0.2.0-beta.2",
        "0.2.0-beta.10",
        "0.2.0-rc.1",
        "0.2.0",
        "0.2.1",
        "0.2.9",
        "0.2.10",
        "0.3.0",
        "1.0.0",
    ]
    parsed = [ProductVersion.parse_semver(text) for text in versions]
    assert sorted(reversed(parsed)) == parsed
    assert all(first < second for first, second in zip(parsed, parsed[1:]))
    assert parsed[2] == ProductVersion.parse_pep440("0.2.0b2")
    assert not parsed[2] < ProductVersion.parse_pep440("0.2.0b2")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "0.2",
        "v0.2.0",
        "0.2.0 ",
        "0.2.0\n",
        "00.2.0",
        "0.02.0",
        "0.2.00",
        "0.2.0-beta.01",
        "0.2.0-beta",
        "0.2.0-Beta.1",
        "0.2.0-preview.1",
        "0.2.0-beta.1.extra",
        "0.2.0+build",
        "0.2.0b1",
        "0.2.０",
    ],
)
def test_invalid_public_versions(text: str) -> None:
    with pytest.raises(ValueError):
        ProductVersion.parse_semver(text)


@pytest.mark.parametrize(
    "text",
    [
        "0.2",
        "0.2.0-beta.1",
        "0.2.0b01",
        "0.2.0b",
        "0.2.0B1",
        "0.2.0.dev1",
        "1!0.2.0",
        "0.2.0.post1",
        "0.2.0+local",
    ],
)
def test_unsupported_packaging_versions(text: str) -> None:
    with pytest.raises(ValueError):
        ProductVersion.parse_pep440(text)


def test_installed_version_matches_project_and_lock() -> None:
    project = loads(Path("pyproject.toml").read_text())["project"]
    lock = loads(Path("uv.lock").read_text())
    locked_project = next(p for p in lock["package"] if p["name"] == project["name"])
    assert (
        installed_version().to_pep440()
        == project["version"]
        == locked_project["version"]
    )


def test_installed_version_does_not_guess_when_metadata_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(versioning, "version", missing)
    with pytest.raises(PackageNotFoundError):
        installed_version()


@pytest.mark.parametrize("component", ["major", "minor", "patch"])
def test_core_component_range_is_shared_by_constructor_and_parsers(
    component: str,
) -> None:
    max_core = (1 << 64) - 1
    parsed = []
    for value in (0, max_core - 1, max_core):
        components = dict.fromkeys(("major", "minor", "patch"), 0)
        components[component] = value
        version = ProductVersion(**components)
        text = ".".join(str(number) for number in components.values())
        assert str(version) == version.to_pep440() == text
        assert ProductVersion.parse_semver(text) == version
        assert ProductVersion.parse_pep440(text) == version
        parsed.append(version)

    assert parsed[0] < parsed[1] < parsed[2]
    for value in (-1, max_core + 1):
        components[component] = value
        text = ".".join(str(number) for number in components.values())
        with pytest.raises(ValueError):
            ProductVersion(**components)
        with pytest.raises(ValueError):
            ProductVersion.parse_semver(text)
        with pytest.raises(ValueError):
            ProductVersion.parse_pep440(text)


@pytest.mark.parametrize("component", ["major", "minor", "patch"])
@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_core_component_constructor_rejects_wrong_types(
    component: str, value: object
) -> None:
    components = dict.fromkeys(("major", "minor", "patch"), 0)
    components[component] = value
    with pytest.raises(ValueError, match="unsigned 64-bit"):
        ProductVersion(**components)


def test_prerelease_sequence_is_not_limited_to_core_component_range() -> None:
    number = 1 << 64
    semver = f"0.2.0-beta.{number}"
    pep440 = f"0.2.0b{number}"
    version = ProductVersion.parse_semver(semver)
    assert ProductVersion.parse_pep440(pep440) == version
    assert str(version) == semver
    assert version.to_pep440() == pep440
    assert ProductVersion.parse_semver(f"0.2.0-beta.{number - 1}") < version
