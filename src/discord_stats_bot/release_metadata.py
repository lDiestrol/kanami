"""Validate release metadata and rank update candidates without side effects."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import cast
from urllib.parse import urlsplit

from discord_stats_bot.versioning import ProductVersion, ReleaseStage

_GIT_SHA = re.compile(r"[0-9a-f]{40}")
_INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")


class ReleaseChannel(StrEnum):
    STABLE = "stable"
    BETA = "beta"
    CANDIDATE = "candidate"


class Compatibility(StrEnum):
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    UNKNOWN = "unknown"


_CHANNEL_PRERELEASE = {
    ReleaseChannel.STABLE: ReleaseStage.STABLE,
    ReleaseChannel.BETA: ReleaseStage.BETA,
    ReleaseChannel.CANDIDATE: ReleaseStage.RC,
}


def _object(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _validate_optional_bool(value: object, field: str) -> None:
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean or null")


def _published_date(value: object) -> date:
    text = _text(value, "published_on")
    result = date.fromisoformat(text)
    if text != result.isoformat():
        raise ValueError("published_on must use YYYY-MM-DD")
    return result


def _validate_notes_url(value: str) -> None:
    text = _text(value, "notes_url")
    if _INVALID_PERCENT_ESCAPE.search(text):
        raise ValueError("notes_url contains an invalid percent escape")
    if any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in text):
        raise ValueError("notes_url must be an absolute HTTPS URL")
    url = urlsplit(text)
    if url.scheme != "https" or not url.hostname or url.username is not None:
        raise ValueError("notes_url must be an absolute HTTPS URL without credentials")
    # Accessing the port also rejects invalid or out-of-range values.
    if url.port == 0:
        raise ValueError("notes_url port must be positive")


@dataclass(frozen=True, slots=True)
class ReleaseSummary:
    title: str
    summary: str
    highlights: tuple[str, ...]

    def __post_init__(self) -> None:
        _text(self.title, "title")
        _text(self.summary, "summary")
        if not isinstance(self.highlights, tuple):
            raise ValueError("highlights must be a tuple")
        for item in self.highlights:
            _text(item, "highlights[]")

    @classmethod
    def _from_mapping(cls, value: object, field: str) -> "ReleaseSummary":
        data = _object(value, field)
        highlights = data.get("highlights", [])
        if not isinstance(highlights, list):
            raise ValueError(f"{field}.highlights must be an array")
        return cls(
            title=cast(str, data.get("title")),
            summary=cast(str, data.get("summary")),
            highlights=tuple(highlights),
        )


@dataclass(frozen=True, slots=True)
class ReleaseMetadata:
    version: ProductVersion
    git_sha: str
    published_on: date
    notes_url: str
    en: ReleaseSummary
    ru: ReleaseSummary
    compatibility: Compatibility
    migration_required: bool | None
    restart_required: bool | None
    backup_required: bool | None
    rollback_limitations: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.version, ProductVersion):
            raise ValueError("version must be a ProductVersion")
        if (
            not _GIT_SHA.fullmatch(_text(self.git_sha, "git_sha"))
            or self.git_sha == "0" * 40
        ):
            raise ValueError("git_sha must be a full nonzero lowercase Git SHA")
        if type(self.published_on) is not date:
            raise ValueError("published_on must be a date")
        _validate_notes_url(self.notes_url)
        if not isinstance(self.en, ReleaseSummary) or not isinstance(
            self.ru, ReleaseSummary
        ):
            raise ValueError("en and ru must be release summaries")
        if not isinstance(self.compatibility, Compatibility):
            raise ValueError("compatibility must be a Compatibility declaration")
        _validate_optional_bool(self.migration_required, "migration_required")
        _validate_optional_bool(self.restart_required, "restart_required")
        _validate_optional_bool(self.backup_required, "backup_required")
        if self.rollback_limitations is not None:
            _text(self.rollback_limitations, "rollback_limitations")

    @classmethod
    def from_mapping(cls, value: object) -> "ReleaseMetadata":
        """Validate a decoded release metadata v1 JSON object."""
        data = _object(value, "release")
        schema_version = data.get("schema_version")
        if type(schema_version) is not int or schema_version != 1:
            raise ValueError("Unsupported release metadata schema_version")
        if data.get("product") != "kanami":
            raise ValueError("Unsupported release metadata product")
        version = ProductVersion.parse_semver(_text(data.get("version"), "version"))
        if data.get("tag") != version.tag:
            raise ValueError("tag must match the canonical version")
        if data.get("classification") != version.stage.name.lower():
            raise ValueError("classification must match the canonical version")
        summaries = _object(data.get("summaries"), "summaries")
        compatibility = data.get("compatibility")
        return cls(
            version=version,
            git_sha=cast(str, data.get("git_sha")),
            published_on=_published_date(data.get("published_on")),
            notes_url=cast(str, data.get("notes_url")),
            en=ReleaseSummary._from_mapping(summaries.get("en"), "summaries.en"),
            ru=ReleaseSummary._from_mapping(summaries.get("ru"), "summaries.ru"),
            compatibility=(
                Compatibility(compatibility)
                if compatibility is not None
                else Compatibility.UNKNOWN
            ),
            migration_required=cast(bool | None, data.get("migration_required")),
            restart_required=cast(bool | None, data.get("restart_required")),
            backup_required=cast(bool | None, data.get("backup_required")),
            rollback_limitations=cast(str | None, data.get("rollback_limitations")),
        )


def select_update(
    installed: ProductVersion,
    releases: Iterable[ReleaseMetadata],
    channel: ReleaseChannel | str = ReleaseChannel.STABLE,
) -> ReleaseMetadata | None:
    """Return the newest eligible candidate, without authorizing installation."""
    prerelease = _CHANNEL_PRERELEASE[ReleaseChannel(channel)]
    eligible: dict[ProductVersion, ReleaseMetadata] = {}
    for release in releases:
        version = release.version
        if version > installed and version.stage in (ReleaseStage.STABLE, prerelease):
            if eligible.setdefault(version, release) != release:
                raise ValueError(f"Conflicting metadata for release version {version}")
    compatible = (
        release
        for release in eligible.values()
        if release.compatibility is Compatibility.COMPATIBLE
    )
    return max(compatible, key=lambda release: release.version, default=None)
