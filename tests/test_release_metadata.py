from dataclasses import fields, replace
from datetime import date
from json import loads
from pathlib import Path

import pytest

from discord_stats_bot.release_metadata import (
    Compatibility,
    ReleaseChannel,
    ReleaseMetadata,
    ReleaseSummary,
    select_update,
)
from discord_stats_bot.versioning import ProductVersion


def example_release(version: str = "0.2.0", **changes: object) -> dict[str, object]:
    parsed = ProductVersion.parse_semver(version)
    return {
        "schema_version": 1,
        "product": "kanami",
        "version": version,
        "tag": parsed.tag,
        "git_sha": "a" * 40,
        "classification": parsed.stage.name.lower(),
        "published_on": "2030-01-01",
        "notes_url": "https://example.invalid/releases/example",
        "summaries": {
            "en": {
                "title": "Example update",
                "summary": "An illustrative change.",
                "highlights": ["Example highlight"],
            },
            "ru": {"title": "Пример обновления", "summary": "Пример изменения."},
        },
        "compatibility": "compatible",
        **changes,
    }


def test_bilingual_metadata_and_unknown_requirements() -> None:
    release = ReleaseMetadata.from_mapping(example_release(compatibility=None))
    assert release.version.tag == "v0.2.0"
    assert release.en.title == "Example update"
    assert release.en.highlights == ("Example highlight",)
    assert release.ru.title == "Пример обновления"
    assert release.ru.summary == "Пример изменения."
    assert release.ru.highlights == ()
    assert release.compatibility is Compatibility.UNKNOWN
    assert (
        release.migration_required,
        release.restart_required,
        release.backup_required,
        release.rollback_limitations,
    ) == (None, None, None, None)
    assert release.published_on == date(2030, 1, 1)


def test_standalone_metadata_contract_allows_broader_extensions() -> None:
    data = example_release(
        extensions={"fraction": 1.5, "large": 2**60, "nested": [True, None]}
    )
    release = ReleaseMetadata.from_mapping(data)
    assert release.version.tag == "v0.2.0"
    assert data["extensions"] == {
        "fraction": 1.5,
        "large": 2**60,
        "nested": [True, None],
    }


def test_documented_example_matches_contract() -> None:
    fixture = Path(__file__).parent / "fixtures/release_metadata_v1.example.json"
    release = ReleaseMetadata.from_mapping(loads(fixture.read_text(encoding="utf-8")))
    assert release.version.tag == "v0.2.0-beta.1"
    assert release.compatibility is Compatibility.UNKNOWN
    assert (
        select_update(ProductVersion.parse_semver("0.1.0"), [release], "beta") is None
    )


def test_explicit_update_requirements_are_preserved() -> None:
    release = ReleaseMetadata.from_mapping(
        example_release(
            migration_required=False,
            restart_required=True,
            backup_required=None,
            rollback_limitations="Application rollback only.",
        )
    )
    assert release.migration_required is False
    assert release.restart_required is True
    assert release.backup_required is None
    assert release.rollback_limitations == "Application rollback only."


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "product",
        "version",
        "tag",
        "git_sha",
        "classification",
        "published_on",
        "notes_url",
        "summaries",
    ],
)
def test_missing_required_field(field: str) -> None:
    data = example_release()
    del data[field]
    with pytest.raises(ValueError):
        ReleaseMetadata.from_mapping(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", 2),
        ("schema_version", True),
        ("product", "other"),
        ("version", "0.2.0+build"),
        ("tag", "v0.2.1"),
        ("classification", "beta"),
        ("git_sha", "abc1234"),
        ("git_sha", "G" * 40),
        ("git_sha", "A" * 40),
        ("git_sha", "0" * 40),
        ("published_on", "20300101"),
        ("published_on", "2030-02-30"),
        ("notes_url", "/release"),
        ("notes_url", "http://example.invalid/release"),
        ("notes_url", "https://user@example.invalid/release"),
        ("notes_url", "https://example.invalid:70000/release"),
        ("notes_url", "https://example.invalid/a\rb"),
        ("compatibility", "probably"),
        ("migration_required", 0),
        ("restart_required", "false"),
        ("backup_required", []),
        ("rollback_limitations", ""),
    ],
)
def test_invalid_metadata(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        ReleaseMetadata.from_mapping(example_release(**{field: value}))


@pytest.mark.parametrize(
    "locale",
    [
        None,
        {"title": "", "summary": "Example."},
        {"title": "Example"},
        {"title": "Example", "summary": "Example.", "highlights": "Change"},
        {"title": "Example", "summary": "Example.", "highlights": [" "]},
    ],
)
def test_invalid_or_missing_localized_summary(locale: object) -> None:
    data = example_release()
    assert isinstance(summaries := data["summaries"], dict)
    if locale is None:
        del summaries["ru"]
    else:
        summaries["ru"] = locale
    with pytest.raises(ValueError):
        ReleaseMetadata.from_mapping(data)


@pytest.mark.parametrize(
    ("channel", "chosen"),
    [
        (ReleaseChannel.STABLE, "0.2.1"),
        (ReleaseChannel.BETA, "0.3.0-beta.10"),
        (ReleaseChannel.CANDIDATE, "0.3.0-rc.1"),
    ],
)
def test_channel_and_version_determine_selection(
    channel: ReleaseChannel, chosen: str
) -> None:
    versions = (
        "0.3.0-beta.10",
        "0.2.1",
        "0.3.0-beta.2",
        "0.3.0-rc.1",
        "0.4.0-alpha.1",
    )
    catalog = [
        ReleaseMetadata.from_mapping(example_release(ver, published_on="2030-01-02"))
        for ver in versions
    ]
    catalog.append(
        ReleaseMetadata.from_mapping(
            example_release("0.2.0", published_on="2030-01-03")
        )
    )
    selected = select_update(ProductVersion.parse_semver("0.1.0"), catalog, channel)
    assert selected is not None
    assert str(selected.version) == chosen


def test_stable_is_default_and_eligible_in_every_channel() -> None:
    release = ReleaseMetadata.from_mapping(example_release("0.3.0"))
    beta = ReleaseMetadata.from_mapping(example_release("0.3.1-beta.1"))
    installed = ProductVersion.parse_semver("0.2.0")
    assert select_update(installed, [beta, release]) == release
    assert all(
        select_update(installed, [release], channel) for channel in ReleaseChannel
    )


def test_no_downgrade_equal_version_unknown_or_incompatible_candidate() -> None:
    catalog = [
        ReleaseMetadata.from_mapping(example_release("0.1.0")),
        ReleaseMetadata.from_mapping(example_release("0.2.0-beta.1")),
        ReleaseMetadata.from_mapping(example_release("0.3.0-rc.1", compatibility=None)),
        ReleaseMetadata.from_mapping(
            example_release("0.4.0", compatibility="incompatible")
        ),
    ]
    installed = ProductVersion.parse_semver("0.2.0-beta.1")
    assert all(
        select_update(installed, catalog, channel) is None for channel in ReleaseChannel
    )
    with pytest.raises(ValueError):
        select_update(installed, [], "alpha")


def test_conflicting_release_identity_is_rejected() -> None:
    installed = ProductVersion.parse_semver("0.1.0")
    release = ReleaseMetadata.from_mapping(example_release())
    other = ReleaseMetadata.from_mapping(example_release(git_sha="b" * 40))
    assert select_update(installed, [release, release]) == release
    conflicting_compatibility = ReleaseMetadata.from_mapping(
        example_release(compatibility="incompatible")
    )
    for conflicting in (other, conflicting_compatibility):
        with pytest.raises(ValueError, match="Conflicting metadata"):
            select_update(installed, [conflicting, release])


def test_metadata_creation_uses_shared_git_sha_invariant() -> None:
    data = example_release()
    valid = ReleaseMetadata.from_mapping(data)
    direct = {field.name: getattr(valid, field.name) for field in fields(valid)}
    assert ReleaseMetadata(**direct) == valid
    assert replace(valid, migration_required=None) == valid

    with pytest.raises(ValueError, match="git_sha"):
        ReleaseMetadata.from_mapping({**data, "git_sha": "short"})
    with pytest.raises(ValueError, match="git_sha"):
        ReleaseMetadata(**{**direct, "git_sha": "short"})
    with pytest.raises(ValueError, match="git_sha"):
        replace(valid, git_sha="short")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", "0.2.0"),
        ("published_on", "2030-01-01"),
        ("en", {"title": "Example"}),
        ("ru", None),
        ("compatibility", "compatible"),
        ("migration_required", 0),
        ("restart_required", "false"),
        ("backup_required", []),
        ("rollback_limitations", ""),
    ],
)
def test_metadata_replacement_enforces_field_invariants(
    field: str, value: object
) -> None:
    valid = ReleaseMetadata.from_mapping(example_release())
    with pytest.raises(ValueError, match=field):
        replace(valid, **{field: value})


def test_summary_is_validated_and_detached_from_input() -> None:
    data = example_release()
    release = ReleaseMetadata.from_mapping(data)
    summary = ReleaseSummary(
        title="Example update",
        summary="An illustrative change.",
        highlights=("Example highlight",),
    )
    assert release.en == summary
    assert isinstance(summaries := data["summaries"], dict)
    summaries["en"]["highlights"].append("Changed after parsing")
    summaries["en"]["title"] = ""
    assert release.en == summary

    with pytest.raises(ValueError, match="title"):
        ReleaseSummary(title="", summary=summary.summary, highlights=summary.highlights)
    with pytest.raises(ValueError, match="summary"):
        replace(summary, summary=" ")
    with pytest.raises(ValueError, match="highlights"):
        replace(summary, highlights=["mutable"])
    with pytest.raises(ValueError, match="highlights"):
        replace(summary, highlights=("",))


@pytest.mark.parametrize("suffix", ["%ZZ", "%", "%A"])
def test_invalid_notes_url_percent_encoding_is_rejected(suffix: str) -> None:
    url = f"https://example.invalid/releases/{suffix}"
    valid = ReleaseMetadata.from_mapping(example_release())
    with pytest.raises(ValueError, match="percent escape"):
        ReleaseMetadata.from_mapping(example_release(notes_url=url))
    with pytest.raises(ValueError, match="percent escape"):
        replace(valid, notes_url=url)


@pytest.mark.parametrize("suffix", ["%20", "%2F", "%2f", "example"])
def test_valid_notes_url_is_preserved(suffix: str) -> None:
    url = f"https://example.invalid/releases/{suffix}"
    release = ReleaseMetadata.from_mapping(example_release(notes_url=url))
    assert release.notes_url == url
    assert replace(release, notes_url=url).notes_url == url
