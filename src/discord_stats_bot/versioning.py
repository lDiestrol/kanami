"""Product version for the supported SemVer and PEP 440 subset."""

import re
from dataclasses import dataclass
from enum import IntEnum
from importlib.metadata import version

_MAX_CORE_COMPONENT = (1 << 64) - 1
_NUMBER = r"(0|[1-9][0-9]*)"
_RELEASE = rf"{_NUMBER}\.{_NUMBER}\.{_NUMBER}"
_SEMVER = re.compile(rf"{_RELEASE}(?:-(alpha|beta|rc)\.{_NUMBER})?")
_PEP440 = re.compile(rf"{_RELEASE}(?:(a|b|rc){_NUMBER})?")


class ReleaseStage(IntEnum):
    ALPHA = 0
    BETA = 1
    RC = 2
    STABLE = 3


_PYTHON_STAGES = {
    ReleaseStage.ALPHA: "a",
    ReleaseStage.BETA: "b",
    ReleaseStage.RC: "rc",
}
_STAGES = {
    **{stage.name.lower(): stage for stage in ReleaseStage},
    **{label: stage for stage, label in _PYTHON_STAGES.items()},
}


@dataclass(frozen=True, order=True, slots=True)
class ProductVersion:
    major: int
    minor: int
    patch: int
    stage: ReleaseStage = ReleaseStage.STABLE
    sequence: int = 0

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or not 0 <= value <= _MAX_CORE_COMPONENT
            for value in (self.major, self.minor, self.patch)
        ):
            raise ValueError("Major, minor and patch must be unsigned 64-bit integers")
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("Prerelease sequence must be a non-negative integer")
        if not isinstance(self.stage, ReleaseStage):
            raise ValueError("Invalid release stage")
        if self.stage is ReleaseStage.STABLE and self.sequence:
            raise ValueError("Stable versions have no prerelease sequence")

    @classmethod
    def parse_semver(cls, text: str) -> "ProductVersion":
        return cls._parse(text, _SEMVER, "SemVer")

    @classmethod
    def parse_pep440(cls, text: str) -> "ProductVersion":
        return cls._parse(text, _PEP440, "PEP 440")

    @classmethod
    def _parse(
        cls, text: str, pattern: re.Pattern[str], format_name: str
    ) -> "ProductVersion":
        match = pattern.fullmatch(text) if isinstance(text, str) else None
        if match is None:
            raise ValueError(f"Unsupported Kanami {format_name} version")
        major, minor, patch, label, sequence = match.groups()
        stage = _STAGES[label] if label is not None else ReleaseStage.STABLE
        return cls(int(major), int(minor), int(patch), stage, int(sequence or 0))

    def __str__(self) -> str:
        release = f"{self.major}.{self.minor}.{self.patch}"
        if self.stage is ReleaseStage.STABLE:
            return release
        return f"{release}-{self.stage.name.lower()}.{self.sequence}"

    def to_pep440(self) -> str:
        release = f"{self.major}.{self.minor}.{self.patch}"
        if self.stage is ReleaseStage.STABLE:
            return release
        return f"{release}{_PYTHON_STAGES[self.stage]}{self.sequence}"

    @property
    def tag(self) -> str:
        return f"v{self}"


def installed_version() -> ProductVersion:
    """Read the installed distribution, including uv editable installs."""
    return ProductVersion.parse_pep440(version("discord-stats-bot"))
