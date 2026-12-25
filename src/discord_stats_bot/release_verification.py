"""Verify release trust in a controlled local directory before any activation."""

import hashlib
import json
import os
import stat
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

from discord_stats_bot.release_manifest import (
    MAX_MANIFEST,
    MAX_PROVENANCE_BUNDLE,
    UnsupportedManifestSchema,
    _unique,
    describe_file,
    parse_manifest,
)
from discord_stats_bot.release_metadata import ReleaseMetadata
from discord_stats_bot.release_trust_policy import (
    MAX_POLICY,
    ReleaseIdentity,
    TrustPolicy,
    UnsupportedPolicySchema,
    VerifiedRelease,
    decode_packet,
    parse_trust_policy,
)

MANIFEST_NAME = "release-manifest.json"
SIGNATURE_NAME = "release-manifest.json.minisig"
MAX_SIGNATURE = 8 * 1024
MAX_BUNDLE = MAX_PROVENANCE_BUNDLE
MAX_TRUSTED_ROOT = 256 * 1024
MAX_VERIFIER_OUTPUT = 4 * MAX_BUNDLE
PREDICATE_TYPE = "https://slsa.dev/provenance/v1"
SUPPORTED_GH_VERSION = b"2.108.0"
OIDC_ISSUER = "https://token.actions.githubusercontent.com"


class VerificationCode(StrEnum):
    VERIFIED = "verified"
    MALFORMED_INPUT = "malformed_input"
    UNSUPPORTED_SCHEMA = "unsupported_schema"
    INVALID_POLICY = "invalid_policy"
    UNTRUSTED_BOOTSTRAP = "untrusted_bootstrap"
    POLICY_MISMATCH = "policy_mismatch"
    STALE_TRUST_STATE = "stale_trust_state"
    MISSING_SIGNATURE = "missing_signature"
    INVALID_SIGNATURE = "invalid_signature"
    UNTRUSTED_KEY = "untrusted_key"
    REVOKED_KEY = "revoked_key"
    VERIFIER_UNAVAILABLE = "verifier_unavailable"
    VERIFIER_FAILURE = "verifier_failure"
    ARTIFACT_MISSING = "artifact_missing"
    ARTIFACT_SIZE_MISMATCH = "artifact_size_mismatch"
    ARTIFACT_DIGEST_MISMATCH = "artifact_digest_mismatch"
    PROVENANCE_MISSING = "provenance_missing"
    PROVENANCE_DIGEST_MISMATCH = "provenance_digest_mismatch"
    INVALID_PROVENANCE = "invalid_provenance"
    PROVENANCE_SUBJECT_MISMATCH = "provenance_subject_mismatch"
    PROVENANCE_IDENTITY_MISMATCH = "provenance_identity_mismatch"


@dataclass(frozen=True, slots=True)
class VerificationResult:
    code: VerificationCode
    artifact_id: str | None = None
    release: VerifiedRelease | None = None

    def to_mapping(self) -> dict:
        """Return the versioned verification result for JSON consumers."""
        value = {"result_version": 1, "code": self.code.value}
        if self.artifact_id is not None:
            value["artifact_id"] = self.artifact_id
        if self.release is not None:
            version = self.release.identity.version
            value["release"] = {
                "product": "kanami",
                "version": str(version),
                "tag": version.tag,
                "classification": version.stage.name.lower(),
                "git_sha": self.release.source_sha,
                "manifest_sha256": self.release.identity.manifest_sha256,
                "owner_key_id": self.release.owner_key_id,
                "policy_sha256": self.release.policy_sha256,
                "verified_at": self.release.verified_at,
                "compatibility": self.release.compatibility.value,
            }
        return value


class _Rejected(Exception):
    def __init__(self, code: VerificationCode, artifact_id: str | None = None):
        self.code = code
        self.artifact_id = artifact_id


def _read_file(
    path: Path,
    limit: int,
    invalid: VerificationCode,
    missing: VerificationCode,
) -> bytes:
    try:
        # Nonblocking open prevents a FIFO supplied as an input from hanging verification.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= limit:
                raise _Rejected(invalid)
            data = stream.read(limit + 1)
            if len(data) != info.st_size:
                raise _Rejected(invalid)
            return data
    except FileNotFoundError:
        raise _Rejected(missing) from None
    except OSError:
        raise _Rejected(invalid) from None


def _local_path(path: Path, release_dir: Path) -> Path:
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        raise _Rejected(VerificationCode.UNTRUSTED_BOOTSTRAP) from None
    if path.absolute().is_relative_to(release_dir) or resolved.is_relative_to(
        release_dir
    ):
        raise _Rejected(VerificationCode.UNTRUSTED_BOOTSTRAP)
    return resolved


def _key_id(signature: bytes) -> str:
    try:
        untrusted, main, trusted, comment_sig = signature.removesuffix(b"\n").split(
            b"\n"
        )
        for comment, prefix in (
            (untrusted, "untrusted comment: "),
            (trusted, "trusted comment: "),
        ):
            value = comment.decode("utf-8")
            if not value.startswith(prefix) or any(
                not ch.isprintable() and ch != "\t" for ch in value
            ):
                raise ValueError("Invalid Minisign comment")
        packet = decode_packet(main, 74)
        decode_packet(comment_sig, 64)
        if packet[:2] != b"ED":
            raise ValueError("Unsupported Minisign signature format")
    except ValueError:
        raise _Rejected(VerificationCode.INVALID_SIGNATURE) from None
    return packet[2:10][::-1].hex()


def _run_verifier(
    tool: Path,
    args: tuple[str, ...],
    scratch: Path,
    *,
    timeout: int,
    rejected: VerificationCode,
    artifact_id: str | None = None,
    output_limit: int = 0,
) -> bytes:
    if not tool.is_absolute():
        raise _Rejected(VerificationCode.VERIFIER_UNAVAILABLE, artifact_id)
    env = {
        "HOME": str(scratch),
        "GH_CONFIG_DIR": str(scratch / "gh-config"),
        "XDG_CACHE_HOME": str(scratch / "cache"),
        "GH_NO_UPDATE_NOTIFIER": "1",
        "GH_PROMPT_DISABLED": "1",
        "GH_HOST": "github.com",
    }
    try:
        with TemporaryFile(dir=scratch) as output:
            result = subprocess.run(
                [str(tool), *args],
                cwd=scratch,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=output if output_limit else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
            if result.returncode == 1:
                raise _Rejected(rejected, artifact_id)
            if result.returncode != 0:
                raise _Rejected(VerificationCode.VERIFIER_FAILURE, artifact_id)
            output.seek(0)
            data = output.read(output_limit + 1)
            if len(data) > output_limit:
                raise _Rejected(VerificationCode.VERIFIER_FAILURE, artifact_id)
            return data
    except OSError:
        raise _Rejected(VerificationCode.VERIFIER_UNAVAILABLE, artifact_id) from None
    except subprocess.TimeoutExpired:
        raise _Rejected(VerificationCode.VERIFIER_FAILURE, artifact_id) from None


def _verify_owner(
    manifest: bytes, signature: bytes, policy: TrustPolicy, tool: Path, scratch: Path
) -> str:
    key_id = _key_id(signature)
    key = next((key for key in policy.keys if key.key_id == key_id), None)
    if key is None:
        raise _Rejected(VerificationCode.UNTRUSTED_KEY)
    if key.revoked:
        raise _Rejected(VerificationCode.REVOKED_KEY)
    manifest_path = scratch / MANIFEST_NAME
    signature_path = scratch / SIGNATURE_NAME
    manifest_path.write_bytes(manifest)
    signature_path.write_bytes(signature)
    _run_verifier(
        tool,
        (
            "-V",
            "-H",
            "-q",
            "-m",
            str(manifest_path),
            "-x",
            str(signature_path),
            "-P",
            key.public_key,
        ),
        scratch,
        timeout=15,
        rejected=VerificationCode.INVALID_SIGNATURE,
    )
    return key_id


def _check_artifact(directory: Path, asset: dict) -> None:
    path = directory / asset["filename"]
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise _Rejected(VerificationCode.MALFORMED_INPUT, asset["id"])
        if info.st_size != asset["size"]:
            raise _Rejected(VerificationCode.ARTIFACT_SIZE_MISMATCH, asset["id"])
        actual = describe_file(path)
    except FileNotFoundError:
        raise _Rejected(VerificationCode.ARTIFACT_MISSING, asset["id"]) from None
    except (OSError, ValueError):
        raise _Rejected(VerificationCode.MALFORMED_INPUT, asset["id"]) from None
    if actual["size"] != asset["size"]:
        raise _Rejected(VerificationCode.ARTIFACT_SIZE_MISMATCH, asset["id"])
    if actual["sha256"] != asset["sha256"]:
        raise _Rejected(VerificationCode.ARTIFACT_DIGEST_MISMATCH, asset["id"])


def _preflight_gh(tool: Path, scratch: Path) -> None:
    output = _run_verifier(
        tool,
        ("--version",),
        scratch,
        timeout=15,
        rejected=VerificationCode.VERIFIER_UNAVAILABLE,
        output_limit=4096,
    )
    lines = output.splitlines()
    fields = lines[0].split() if lines else []
    if fields[:3] != [b"gh", b"version", SUPPORTED_GH_VERSION]:
        raise _Rejected(VerificationCode.VERIFIER_UNAVAILABLE)


def _provenance_results(
    tool: Path,
    artifact_path: Path,
    bundle_path: Path,
    root_path: Path,
    repository: str,
    scratch: Path,
    artifact_id: str,
) -> list:
    output = _run_verifier(
        tool,
        (
            "attestation",
            "verify",
            str(artifact_path),
            "--repo",
            repository,
            "--bundle",
            str(bundle_path),
            "--custom-trusted-root",
            str(root_path),
            "--digest-alg",
            "sha256",
            "--predicate-type",
            PREDICATE_TYPE,
            "--cert-oidc-issuer",
            OIDC_ISSUER,
            "--format",
            "json",
        ),
        scratch,
        timeout=90,
        rejected=VerificationCode.INVALID_PROVENANCE,
        artifact_id=artifact_id,
        output_limit=MAX_VERIFIER_OUTPUT,
    )
    try:
        results = json.loads(output.decode("utf-8"), object_pairs_hook=_unique)
        if type(results) is not list or not results:
            raise ValueError("Expected verified attestation results")
        return results
    except (ValueError, RecursionError):
        raise _Rejected(VerificationCode.VERIFIER_FAILURE, artifact_id) from None


def _check_claims(
    results: list, asset: dict, manifest: dict, policy: TrustPolicy
) -> None:
    metadata = manifest["metadata"]
    build = manifest["build"]
    ref = f"refs/tags/{metadata['tag']}"
    source = f"https://github.com/{policy.repository}"
    workflow = f"{source}/{policy.workflow}@{ref}"
    sha = metadata["git_sha"]
    run = f"{source}/actions/runs/{build['run_id']}/attempts/{build['attempt']}"
    expected = {
        "issuer": OIDC_ISSUER,
        "subjectAlternativeName": workflow,
        "buildSignerURI": workflow,
        "buildSignerDigest": sha,
        "buildConfigURI": workflow,
        "buildConfigDigest": sha,
        "sourceRepositoryURI": source,
        "sourceRepositoryIdentifier": policy.repository_id,
        "sourceRepositoryDigest": sha,
        "sourceRepositoryRef": ref,
        "runnerEnvironment": "github-hosted",
        "buildTrigger": policy.trigger,
        "runInvocationURI": run,
        "sourceRepositoryVisibilityAtSigning": "public",
    }
    subject_matched = False
    identity_matched = False
    seen_records = set()
    verified_bindings = set()
    expected_digests = {
        payload["filename"]: payload["sha256"] for payload in manifest["artifacts"]
    }
    try:
        for record in results:
            record_id = json.dumps(record, sort_keys=True, separators=(",", ":"))
            if record_id in seen_records:
                raise _Rejected(VerificationCode.INVALID_PROVENANCE, asset["id"])
            seen_records.add(record_id)
            result = record["verificationResult"]
            statement = result["statement"]
            if statement["predicateType"] != PREDICATE_TYPE:
                continue
            subjects = {}
            for subject in statement["subject"]:
                name = subject["name"]
                digest = subject["digest"].get("sha256")
                if not isinstance(name, str) or name in subjects:
                    raise _Rejected(VerificationCode.INVALID_PROVENANCE, asset["id"])
                subjects[name] = digest
            matches_asset = subjects.get(asset["filename"]) == asset["sha256"]
            subject_matched |= matches_asset
            certificate = result["signature"]["certificate"]
            if not all(
                certificate.get(key) == value for key, value in expected.items()
            ):
                continue
            timestamps = result.get("verifiedTimestamps", [])
            if any(
                item.get("type") == "Tlog"
                and isinstance(item.get("timestamp"), str)
                and item["timestamp"]
                for item in timestamps
            ):
                verified_bindings.update(
                    (name, digest)
                    for name, digest in subjects.items()
                    if name in expected_digests
                )
                identity_matched |= matches_asset
    except (AttributeError, KeyError, TypeError, RecursionError):
        raise _Rejected(VerificationCode.VERIFIER_FAILURE, asset["id"]) from None
    if identity_matched:
        # Every authorized binding must agree with the signed manifest. This
        # also enforces consistency across the separate per-artifact CLI calls.
        if any(digest != expected_digests[name] for name, digest in verified_bindings):
            raise _Rejected(VerificationCode.INVALID_PROVENANCE, asset["id"])
        return
    code = (
        VerificationCode.PROVENANCE_IDENTITY_MISMATCH
        if subject_matched
        else VerificationCode.PROVENANCE_SUBJECT_MISMATCH
    )
    raise _Rejected(code, asset["id"])


def _verify_release(
    directory: Path,
    policy_path: Path,
    trusted_root_path: Path,
    minisign: Path,
    gh: Path,
    now: int,
    scratch: Path,
) -> VerifiedRelease:
    directory = directory.resolve()
    policy_bytes = _read_file(
        _local_path(policy_path, directory),
        MAX_POLICY,
        VerificationCode.INVALID_POLICY,
        VerificationCode.INVALID_POLICY,
    )
    try:
        policy = parse_trust_policy(policy_bytes)
    except UnsupportedPolicySchema:
        raise _Rejected(VerificationCode.UNSUPPORTED_SCHEMA) from None
    except ValueError:
        raise _Rejected(VerificationCode.INVALID_POLICY) from None
    if not policy.is_current(now):
        raise _Rejected(VerificationCode.STALE_TRUST_STATE)
    if not minisign.is_absolute() or not gh.is_absolute():
        raise _Rejected(VerificationCode.VERIFIER_UNAVAILABLE)
    manifest_bytes = _read_file(
        directory / MANIFEST_NAME,
        MAX_MANIFEST,
        VerificationCode.MALFORMED_INPUT,
        VerificationCode.MALFORMED_INPUT,
    )
    signature = _read_file(
        directory / SIGNATURE_NAME,
        MAX_SIGNATURE,
        VerificationCode.INVALID_SIGNATURE,
        VerificationCode.MISSING_SIGNATURE,
    )
    key_id = _verify_owner(
        manifest_bytes, signature, policy, _local_path(minisign, directory), scratch
    )
    try:
        manifest = parse_manifest(manifest_bytes)
    except UnsupportedManifestSchema:
        raise _Rejected(VerificationCode.UNSUPPORTED_SCHEMA) from None
    except ValueError:
        raise _Rejected(VerificationCode.MALFORMED_INPUT) from None
    metadata = manifest["metadata"]
    build = manifest["build"]
    if (
        metadata["classification"] not in policy.classifications
        or build["repository"] != policy.repository
        or build["workflow"] != policy.workflow
    ):
        raise _Rejected(VerificationCode.POLICY_MISMATCH)

    for asset in manifest["artifacts"]:
        _check_artifact(directory, asset)
    descriptor = build["provenance_bundle"]
    bundle = _read_file(
        directory / descriptor["filename"],
        MAX_BUNDLE,
        VerificationCode.INVALID_PROVENANCE,
        VerificationCode.PROVENANCE_MISSING,
    )
    if (
        len(bundle) != descriptor["size"]
        or hashlib.sha256(bundle).hexdigest() != descriptor["sha256"]
    ):
        raise _Rejected(VerificationCode.PROVENANCE_DIGEST_MISMATCH)
    trusted_root = _read_file(
        _local_path(trusted_root_path, directory),
        MAX_TRUSTED_ROOT,
        VerificationCode.POLICY_MISMATCH,
        VerificationCode.POLICY_MISMATCH,
    )
    if hashlib.sha256(
        trusted_root
    ).hexdigest() != policy.trusted_root_sha256 or not trusted_root.endswith(b"\n"):
        raise _Rejected(VerificationCode.POLICY_MISMATCH)
    bundle_path = scratch / "provenance.jsonl"
    bundle_path.write_bytes(bundle)
    root_path = scratch / "trusted-root.jsonl"
    root_path.write_bytes(trusted_root)
    tool = _local_path(gh, directory)
    _preflight_gh(tool, scratch)
    for asset in manifest["artifacts"]:
        claims = _provenance_results(
            tool,
            directory / asset["filename"],
            bundle_path,
            root_path,
            policy.repository,
            scratch,
            asset["id"],
        )
        _check_claims(claims, asset, manifest, policy)
    release_metadata = ReleaseMetadata.from_mapping(metadata)
    return VerifiedRelease(
        identity=ReleaseIdentity(
            release_metadata.version,
            hashlib.sha256(manifest_bytes).hexdigest(),
        ),
        source_sha=metadata["git_sha"],
        owner_key_id=key_id,
        policy_sha256=policy.digest,
        verified_at=now,
        compatibility=release_metadata.compatibility,
    )


def verify_release(
    directory: Path,
    *,
    policy_path: Path,
    trusted_root_path: Path,
    minisign: Path,
    gh: Path,
    now: int,
) -> VerificationResult:
    """Verify local release files. The caller provides trusted tools, paths and time.

    Payloads must be in a controlled directory without concurrent writers.
    Verification never stages an install or grants permission to activate it.
    """
    try:
        with TemporaryDirectory(prefix="kanami-verify-") as scratch:
            release = _verify_release(
                directory,
                policy_path,
                trusted_root_path,
                minisign,
                gh,
                now,
                Path(scratch),
            )
    except _Rejected as error:
        return VerificationResult(error.code, artifact_id=error.artifact_id)
    except (OSError, RuntimeError):
        return VerificationResult(VerificationCode.VERIFIER_FAILURE)
    return VerificationResult(VerificationCode.VERIFIED, release=release)
