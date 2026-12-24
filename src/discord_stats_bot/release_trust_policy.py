"""Local trust policy and update eligibility for release verification."""

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass
from enum import StrEnum

from discord_stats_bot.release_manifest import _unique
from discord_stats_bot.release_metadata import Compatibility, ReleaseChannel
from discord_stats_bot.versioning import ProductVersion, ReleaseStage

MAX_POLICY = 64 * 1024
MAX_SAFE_INTEGER = (1 << 53) - 1
DISCOVERY_INTERVAL_SECONDS = 24 * 60 * 60
_CLASSIFICATIONS = {"stable", "beta", "rc"}
_SHA256 = re.compile(r"[0-9a-f]{64}")
_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
_WORKFLOW = re.compile(r"\.github/workflows/[A-Za-z0-9_-]{1,100}\.ya?ml")
_REPOSITORY_ID = re.compile(r"[1-9][0-9]{0,19}")


class UnsupportedPolicySchema(ValueError):
    """The local policy uses an unsupported version."""


@dataclass(frozen=True, slots=True)
class OwnerKey:
    key_id: str
    public_key: str
    revoked: bool


@dataclass(frozen=True, slots=True)
class TrustPolicy:
    repository: str
    repository_id: str
    workflow: str
    trigger: str
    trusted_root_sha256: str
    keys: tuple[OwnerKey, ...]
    classifications: frozenset[str]
    checked_at: int
    expires_at: int
    max_verification_age_seconds: int
    digest: str

    def is_current(self, now: int) -> bool:
        return type(now) is int and self.checked_at <= now < self.expires_at


def _object(value: object, fields: str) -> dict:
    if type(value) is not dict or value.keys() != set(fields.split()):
        raise ValueError("Invalid trust policy fields")
    return value


def _match(value: object, pattern: re.Pattern) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise ValueError("Invalid trust policy identifier")
    return value


def _integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid trust policy integer")
    return value


def decode_packet(text: bytes, length: int) -> bytes:
    """Decode canonical Base64 used by the supported Minisign packets."""
    try:
        packet = base64.b64decode(text, validate=True)
    except binascii.Error as exc:
        raise ValueError("Invalid Minisign encoding") from exc
    if len(packet) != length or base64.b64encode(packet) != text:
        raise ValueError("Invalid Minisign packet")
    return packet


def _owner_key(value: object) -> OwnerKey:
    entry = _object(value, "key_id public_key status")
    public_key = entry["public_key"]
    if not isinstance(public_key, str) or len(public_key) != 56:
        raise ValueError("Invalid owner public key")
    packet = decode_packet(public_key.encode("ascii"), 42)
    key_id = packet[2:10][::-1].hex()
    if packet[:2] != b"Ed" or key_id != entry["key_id"]:
        raise ValueError("Invalid owner public key or key ID")
    if entry["status"] not in ("active", "revoked"):
        raise ValueError("Invalid owner key status")
    return OwnerKey(key_id, public_key, entry["status"] == "revoked")


def parse_trust_policy(data: bytes) -> TrustPolicy:
    """Parse policy bytes already obtained from trusted local storage."""
    if len(data) > MAX_POLICY:
        raise ValueError("Trust policy exceeds the size limit")
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid trust policy encoding or nesting") from exc
    version = value.get("policy_version") if type(value) is dict else None
    if type(version) is not int:
        raise ValueError("Invalid trust policy version")
    if version != 1:
        raise UnsupportedPolicySchema("Unsupported trust policy version")
    policy = _object(
        value, "policy_version product provenance owner_keys classifications freshness"
    )
    if policy["product"] != "kanami":
        raise ValueError("Unsupported trust policy product")

    provenance = _object(
        policy["provenance"],
        "repository repository_id workflow trigger trusted_root_sha256",
    )
    if provenance["trigger"] not in ("push", "workflow_dispatch"):
        raise ValueError("Unsupported provenance trigger")
    classifications = policy["classifications"]
    if type(classifications) is not list or not 1 <= len(classifications) <= 3:
        raise ValueError("Invalid release classifications")
    if any(
        type(item) is not str or item not in _CLASSIFICATIONS
        for item in classifications
    ):
        raise ValueError("Unknown release classification")
    if len(set(classifications)) != len(classifications):
        raise ValueError("Duplicate release classification")
    keys = policy["owner_keys"]
    if type(keys) is not list or not 1 <= len(keys) <= 32:
        raise ValueError("Invalid number of owner keys")
    owner_keys = tuple(map(_owner_key, keys))
    if len({key.key_id for key in owner_keys}) != len(owner_keys):
        raise ValueError("Duplicate owner key ID")
    if len(
        {decode_packet(key.public_key.encode(), 42)[10:] for key in owner_keys}
    ) != len(owner_keys):
        raise ValueError("Owner key material cannot have multiple key IDs")

    freshness = _object(
        policy["freshness"], "checked_at expires_at max_verification_age_seconds"
    )
    checked_at = _integer(freshness["checked_at"], 1, MAX_SAFE_INTEGER)
    return TrustPolicy(
        repository=_match(provenance["repository"], _REPOSITORY),
        repository_id=_match(provenance["repository_id"], _REPOSITORY_ID),
        workflow=_match(provenance["workflow"], _WORKFLOW),
        trigger=provenance["trigger"],
        trusted_root_sha256=_match(provenance["trusted_root_sha256"], _SHA256),
        keys=owner_keys,
        classifications=frozenset(classifications),
        checked_at=checked_at,
        expires_at=_integer(freshness["expires_at"], checked_at + 1, MAX_SAFE_INTEGER),
        max_verification_age_seconds=_integer(
            freshness["max_verification_age_seconds"], 1, DISCOVERY_INTERVAL_SECONDS
        ),
        digest=hashlib.sha256(data).hexdigest(),
    )


@dataclass(frozen=True, slots=True)
class ReleaseIdentity:
    version: ProductVersion
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class VerifiedRelease:
    identity: ReleaseIdentity
    source_sha: str
    owner_key_id: str
    policy_sha256: str
    verified_at: int
    compatibility: Compatibility = Compatibility.UNKNOWN


class UpdateEligibility(StrEnum):
    ELIGIBLE = "eligible"
    STALE_TRUST_STATE = "stale_trust_state"
    STALE_VERIFICATION = "stale_verification"
    IDENTITY_CONFLICT = "identity_conflict"
    NOT_NEWER = "not_newer"
    CHANNEL_MISMATCH = "channel_mismatch"
    COMPATIBILITY_REQUIRED = "compatibility_required"


_CHANNEL_STAGE = {
    ReleaseChannel.STABLE: ReleaseStage.STABLE,
    ReleaseChannel.BETA: ReleaseStage.BETA,
    ReleaseChannel.CANDIDATE: ReleaseStage.RC,
}


def evaluate_update(
    release: VerifiedRelease,
    policy: TrustPolicy,
    high_water: ReleaseIdentity | None,
    channel: ReleaseChannel,
    now: int,
) -> UpdateEligibility:
    """Evaluate an ordinary update against caller-protected local state."""
    if high_water is None or not policy.is_current(now):
        return UpdateEligibility.STALE_TRUST_STATE
    if (
        release.policy_sha256 != policy.digest
        or not policy.checked_at <= release.verified_at <= now
        or now - release.verified_at >= policy.max_verification_age_seconds
    ):
        return UpdateEligibility.STALE_VERIFICATION
    identity = release.identity
    if identity.version == high_water.version and identity != high_water:
        return UpdateEligibility.IDENTITY_CONFLICT
    if identity.version <= high_water.version:
        return UpdateEligibility.NOT_NEWER
    if identity.version.stage not in (ReleaseStage.STABLE, _CHANNEL_STAGE[channel]):
        return UpdateEligibility.CHANNEL_MISMATCH
    if release.compatibility is not Compatibility.COMPATIBLE:
        return UpdateEligibility.COMPATIBILITY_REQUIRED
    return UpdateEligibility.ELIGIBLE
