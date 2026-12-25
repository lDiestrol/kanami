"""Owner crypto, provenance adapter and release policy tests."""

import base64
import hashlib
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from discord_stats_bot import release_verification as verification
from discord_stats_bot.release_manifest import (
    MAX_MANIFEST,
    MAX_PROVENANCE_BUNDLE,
    parse_manifest,
    serialize_manifest,
)
from discord_stats_bot.release_metadata import (
    Compatibility,
    ReleaseChannel,
    ReleaseMetadata,
    select_update,
)
from discord_stats_bot.release_trust_policy import (
    ReleaseIdentity,
    VerifiedRelease,
    evaluate_update,
    parse_trust_policy,
)
from discord_stats_bot.release_verification import VerificationCode as Code
from discord_stats_bot.versioning import ProductVersion

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = FIXTURES / "release_manifest_v1.stable.example.json"
SIGNATURE = FIXTURES / "release_trust_v1.synthetic-manifest.minisig"
POLICY = FIXTURES / "release_trust_v1.synthetic-policy.json"
ROOT = b"synthetic trust root\n"
NOW = 1893456000
TEST_TOOL = Path("/synthetic-test-tools/minisign")
TEST_GH = Path("/synthetic-test-tools/gh")


@pytest.fixture
def local_release(tmp_path):
    directory = tmp_path / "release"
    directory.mkdir()
    policy_path = tmp_path / "policy.json"
    policy_path.write_bytes(POLICY.read_bytes())
    root_path = tmp_path / "trusted-root.json"
    root_path.write_bytes(ROOT)
    manifest = parse_manifest(MANIFEST.read_bytes())
    for item in [*manifest["artifacts"], manifest["build"]["provenance_bundle"]]:
        content = (f"Synthetic bytes for {item['filename']}\n").encode()
        (directory / item["filename"]).write_bytes(content)
        item["size"] = len(content)
        item["sha256"] = hashlib.sha256(content).hexdigest()
    (directory / verification.MANIFEST_NAME).write_bytes(serialize_manifest(manifest))
    (directory / verification.SIGNATURE_NAME).write_bytes(SIGNATURE.read_bytes())
    return directory, policy_path, root_path, manifest


def run_release(local_release, **options):
    directory, policy_path, root_path, _ = local_release
    arguments = dict(
        policy_path=policy_path,
        trusted_root_path=root_path,
        minisign=TEST_TOOL,
        gh=TEST_GH,
        now=NOW,
    )
    return verification.verify_release(directory, **(arguments | options))


def save_manifest(local_release, *, validate=True):
    directory, _, _, manifest = local_release
    data = serialize_manifest(manifest) if validate else json.dumps(manifest).encode()
    (directory / verification.MANIFEST_NAME).write_bytes(data)


def verified_mock_claims(asset):
    repository = "https://github.com/example/kanami"
    workflow = f"{repository}/.github/workflows/release.yml@refs/tags/v0.2.0"
    sha = "1" * 40
    return {
        "verificationResult": {
            "signature": {
                "certificate": {
                    "issuer": "https://token.actions.githubusercontent.com",
                    "subjectAlternativeName": workflow,
                    "buildSignerURI": workflow,
                    "buildSignerDigest": sha,
                    "buildConfigURI": workflow,
                    "buildConfigDigest": sha,
                    "sourceRepositoryURI": repository,
                    "sourceRepositoryIdentifier": "123456789",
                    "sourceRepositoryDigest": sha,
                    "sourceRepositoryRef": "refs/tags/v0.2.0",
                    "runnerEnvironment": "github-hosted",
                    "buildTrigger": "workflow_dispatch",
                    "runInvocationURI": f"{repository}/actions/runs/1/attempts/1",
                    "sourceRepositoryVisibilityAtSigning": "public",
                }
            },
            "verifiedTimestamps": [
                {
                    "type": "Tlog",
                    "uri": "https://rekor.sigstore.dev",
                    "timestamp": "2029-01-01T00:00:00Z",
                }
            ],
            "statement": {
                "predicateType": "https://slsa.dev/provenance/v1",
                "subject": [
                    {"name": asset["filename"], "digest": {"sha256": asset["sha256"]}}
                ],
            },
        }
    }


@pytest.fixture
def mock_verifiers(monkeypatch, local_release):
    directory, _, _, manifest = local_release
    calls = []
    fault = {}

    def completed(command, **options):
        calls.append(command)
        assert options["stdin"] == subprocess.DEVNULL
        assert options["stderr"] == subprocess.DEVNULL
        assert set(options["env"]) == {
            "HOME",
            "GH_CONFIG_DIR",
            "XDG_CACHE_HOME",
            "GH_NO_UPDATE_NOTIFIER",
            "GH_PROMPT_DISABLED",
            "GH_HOST",
        }
        if command[0] == str(TEST_TOOL):
            assert "-H" in command
            assert (
                Path(command[command.index("-m") + 1]).read_bytes()
                == (directory / verification.MANIFEST_NAME).read_bytes()
            )
            return subprocess.CompletedProcess(command, fault.get("minisign", 0))
        assert command[0] == str(TEST_GH)
        if command[1:] == ["--version"]:
            options["stdout"].write(
                fault.get("version", b"gh version 2.108.0 (2026-12-16)\n")
            )
            return subprocess.CompletedProcess(command, 0)
        assert command[1:3] == ["attestation", "verify"]
        assert "--bundle" in command and "--custom-trusted-root" in command
        assert command[command.index("--digest-alg") + 1] == "sha256"
        assert (
            Path(command[command.index("--custom-trusted-root") + 1]).read_bytes()
            == ROOT
        )
        bundle = manifest["build"]["provenance_bundle"]["filename"]
        assert (
            Path(command[command.index("--bundle") + 1]).read_bytes()
            == (directory / bundle).read_bytes()
        )
        asset = next(
            item
            for item in manifest["artifacts"]
            if item["filename"] == Path(command[3]).name
        )
        claims = verified_mock_claims(asset)
        if "mutate" in fault:
            fault["mutate"](claims["verificationResult"])
        records = [claims]
        if "records" in fault:
            records = fault["records"](asset, claims)
        options["stdout"].write(fault.get("stdout", json.dumps(records).encode()))
        return subprocess.CompletedProcess(command, fault.get("gh", 0))

    monkeypatch.setattr(verification.subprocess, "run", completed)
    return calls, fault


def test_mock_pipeline_binds_all_three_artifacts(local_release, mock_verifiers):
    calls, _ = mock_verifiers
    result = run_release(local_release)
    assert result.code is Code.VERIFIED
    assert [Path(command[3]).name for command in calls[2:]] == [
        item["filename"] for item in local_release[3]["artifacts"]
    ]
    mapping = result.to_mapping()
    assert mapping["result_version"] == 1
    assert mapping["release"]["compatibility"] == "unknown"
    assert mapping["release"]["version"] == "0.2.0"
    assert mapping["release"]["git_sha"] == "1" * 40
    assert (
        mapping["release"]["manifest_sha256"]
        == hashlib.sha256(
            (local_release[0] / verification.MANIFEST_NAME).read_bytes()
        ).hexdigest()
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("issuer", "https://example.invalid/oidc"),
        ("subjectAlternativeName", "wrong"),
        ("buildSignerURI", "wrong"),
        ("buildSignerDigest", "2" * 40),
        ("buildConfigURI", "wrong"),
        ("buildConfigDigest", "2" * 40),
        ("sourceRepositoryURI", "https://github.com/example/other"),
        ("sourceRepositoryIdentifier", "123456790"),
        ("sourceRepositoryDigest", "2" * 40),
        ("sourceRepositoryRef", "refs/heads/main"),
        ("runnerEnvironment", "self-hosted"),
        ("buildTrigger", "push"),
        (
            "runInvocationURI",
            "https://github.com/example/kanami/actions/runs/2/attempts/1",
        ),
        (
            "runInvocationURI",
            "https://github.com/example/kanami/actions/runs/1/attempts/2",
        ),
        ("sourceRepositoryVisibilityAtSigning", "private"),
    ],
)
def test_mock_rejects_each_wrong_certificate_claim(
    local_release, mock_verifiers, field, value
):
    _, fault = mock_verifiers
    fault["mutate"] = lambda result: result["signature"]["certificate"].update(
        {field: value}
    )
    assert run_release(local_release).to_mapping() == {
        "result_version": 1,
        "code": "provenance_identity_mismatch",
        "artifact_id": "application",
    }


def test_mock_rejects_missing_verified_claim_and_transparency(
    local_release, mock_verifiers
):
    _, fault = mock_verifiers
    fault["mutate"] = lambda result: result["signature"]["certificate"].pop(
        "runInvocationURI"
    )
    assert run_release(local_release).code is Code.PROVENANCE_IDENTITY_MISMATCH
    fault["mutate"] = lambda result: result.update(
        {"verifiedTimestamps": [{"type": "TimestampAuthority"}]}
    )
    assert run_release(local_release).code is Code.PROVENANCE_IDENTITY_MISMATCH


@pytest.mark.parametrize("mismatch", ["name", "digest"])
def test_mock_rejects_wrong_subject(local_release, mock_verifiers, mismatch):
    _, fault = mock_verifiers
    fault["mutate"] = lambda result: result["statement"]["subject"][0].update(
        {mismatch: "wrong" if mismatch == "name" else {"sha256": "0" * 64}}
    )
    assert run_release(local_release).code is Code.PROVENANCE_SUBJECT_MISMATCH


@pytest.mark.parametrize(
    ("fault", "value", "code"),
    [
        ("minisign", 1, Code.INVALID_SIGNATURE),
        ("minisign", -9, Code.VERIFIER_FAILURE),
        ("minisign", 2, Code.VERIFIER_FAILURE),
        ("gh", 1, Code.INVALID_PROVENANCE),
        ("gh", 2, Code.VERIFIER_FAILURE),
        ("stdout", b"arbitrary unverified JSON", Code.VERIFIER_FAILURE),
        ("stdout", b"[{}]", Code.VERIFIER_FAILURE),
        ("stdout", b"[]", Code.VERIFIER_FAILURE),
    ],
)
def test_mock_failures_close_pipeline(
    local_release, mock_verifiers, fault, value, code
):
    _, faults = mock_verifiers
    faults[fault] = value
    assert run_release(local_release).code is code


@pytest.mark.parametrize(
    ("item", "operation", "code"),
    [
        ("artifact", "missing", Code.ARTIFACT_MISSING),
        ("artifact", "size", Code.ARTIFACT_SIZE_MISMATCH),
        ("artifact", "digest", Code.ARTIFACT_DIGEST_MISMATCH),
        ("bundle", "missing", Code.PROVENANCE_MISSING),
        ("bundle", "size", Code.PROVENANCE_DIGEST_MISMATCH),
        ("bundle", "digest", Code.PROVENANCE_DIGEST_MISMATCH),
    ],
)
def test_local_bytes_checked_before_provenance(
    local_release, mock_verifiers, item, operation, code
):
    directory, _, _, manifest = local_release
    descriptor = (
        manifest["artifacts"][0]
        if item == "artifact"
        else manifest["build"]["provenance_bundle"]
    )
    path = directory / descriptor["filename"]
    match operation:
        case "missing":
            path.unlink()
        case "size":
            path.write_bytes(path.read_bytes() + b"x")
        case "digest":
            path.write_bytes(b"X" + path.read_bytes()[1:])
    assert run_release(local_release).code is code
    assert len(mock_verifiers[0]) == 1


def test_provenance_bundle_limit_is_shared_with_manifest():
    assert MAX_PROVENANCE_BUNDLE == 16_777_216
    assert verification.MAX_BUNDLE == MAX_PROVENANCE_BUNDLE


@pytest.mark.parametrize(
    ("size", "accepted"),
    [
        (0, False),
        (16_777_215, True),
        (16_777_216, True),
        (16_777_217, False),
    ],
)
def test_provenance_bundle_verifier_size_boundary(tmp_path, size, accepted):
    path = tmp_path / "provenance.jsonl"
    with path.open("wb") as stream:
        stream.truncate(size)
    if accepted:
        data = verification._read_file(
            path,
            verification.MAX_BUNDLE,
            Code.INVALID_PROVENANCE,
            Code.PROVENANCE_MISSING,
        )
        assert len(data) == size
    else:
        with pytest.raises(verification._Rejected) as exc:
            verification._read_file(
                path,
                verification.MAX_BUNDLE,
                Code.INVALID_PROVENANCE,
                Code.PROVENANCE_MISSING,
            )
        assert exc.value.code is Code.INVALID_PROVENANCE


def test_verifier_rejects_oversized_provenance_bundle(local_release, mock_verifiers):
    directory, _, _, manifest = local_release
    descriptor = manifest["build"]["provenance_bundle"]
    with (directory / descriptor["filename"]).open("wb") as stream:
        stream.truncate(16_777_217)
    assert run_release(local_release).code is Code.INVALID_PROVENANCE
    assert len(mock_verifiers[0]) == 1


def test_verifier_rejects_declared_oversized_provenance_bundle(
    local_release, mock_verifiers
):
    _, _, _, manifest = local_release
    manifest["build"]["provenance_bundle"]["size"] = 16_777_217
    save_manifest(local_release, validate=False)
    assert run_release(local_release).code is Code.MALFORMED_INPUT
    assert len(mock_verifiers[0]) == 1


def test_verifier_accepts_provenance_bundle_at_exact_limit(
    local_release, mock_verifiers
):
    directory, _, _, manifest = local_release
    descriptor = manifest["build"]["provenance_bundle"]
    bundle = b"\0" * 16_777_216
    (directory / descriptor["filename"]).write_bytes(bundle)
    descriptor["size"] = 16_777_216
    descriptor["sha256"] = hashlib.sha256(bundle).hexdigest()
    save_manifest(local_release)
    calls, _ = mock_verifiers
    result = run_release(local_release)
    assert result.code is Code.VERIFIED
    assert result.release is not None
    assert descriptor["size"] == 16_777_216
    assert [Path(command[3]).name for command in calls[2:]] == [
        item["filename"] for item in manifest["artifacts"]
    ]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("schema", Code.UNSUPPORTED_SCHEMA),
        ("metadata_schema", Code.UNSUPPORTED_SCHEMA),
        ("identity", Code.MALFORMED_INPUT),
        ("profile", Code.MALFORMED_INPUT),
        ("inventory", Code.MALFORMED_INPUT),
        ("repository", Code.POLICY_MISMATCH),
        ("workflow", Code.POLICY_MISMATCH),
        ("classification", Code.POLICY_MISMATCH),
    ],
)
def test_signed_bytes_still_require_valid_manifest_and_policy(
    local_release, mock_verifiers, change, code
):
    directory, _, _, manifest = local_release
    match change:
        case "schema":
            manifest["manifest_version"] = 2
        case "metadata_schema":
            manifest["metadata"]["schema_version"] = 2
        case "identity":
            manifest["metadata"]["tag"] = "v0.2.1"
        case "profile":
            manifest["profiles"][0]["id"] = "unsupported"
        case "inventory":
            manifest.clear()
            manifest["inventory_version"] = 1
        case "repository":
            manifest["build"]["repository"] = "example/other"
        case "workflow":
            manifest["build"]["workflow"] = ".github/workflows/other.yml"
        case "classification":
            manifest["metadata"].update(
                version="0.2.0-alpha.1", tag="v0.2.0-alpha.1", classification="alpha"
            )
    save_manifest(local_release, validate=False)
    assert run_release(local_release).code is code


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("stale", Code.STALE_TRUST_STATE),
        ("unknown_time", Code.STALE_TRUST_STATE),
        ("schema", Code.UNSUPPORTED_SCHEMA),
        ("invalid", Code.INVALID_POLICY),
        ("duplicate_field", Code.INVALID_POLICY),
        ("bootstrap", Code.UNTRUSTED_BOOTSTRAP),
        ("root_bootstrap", Code.UNTRUSTED_BOOTSTRAP),
        ("root_digest", Code.POLICY_MISMATCH),
        ("revoked", Code.REVOKED_KEY),
        ("unknown_key", Code.UNTRUSTED_KEY),
        ("missing_signature", Code.MISSING_SIGNATURE),
        ("malformed_signature", Code.INVALID_SIGNATURE),
        ("oversized_manifest", Code.MALFORMED_INPUT),
    ],
)
def test_fail_closed_inputs(local_release, mock_verifiers, change, code):
    directory, policy_path, root_path, _ = local_release
    sig = directory / verification.SIGNATURE_NAME
    options = {}
    mapping = json.loads(policy_path.read_bytes())
    match change:
        case "stale":
            options["now"] = mapping["freshness"]["expires_at"]
        case "unknown_time":
            options["now"] = NOW - 1
        case "schema":
            mapping["policy_version"] = 2
        case "invalid":
            mapping["freshness"]["expires_at"] = True
        case "duplicate_field":
            policy_path.write_bytes(b'{"policy_version":1,"policy_version":1}')
        case "bootstrap":
            options["policy_path"] = directory / "policy.json"
            options["policy_path"].write_bytes(POLICY.read_bytes())
        case "root_bootstrap":
            options["trusted_root_path"] = directory / "trusted-root.json"
            options["trusted_root_path"].write_bytes(ROOT)
        case "root_digest":
            root_path.write_bytes(b"other root")
        case "revoked":
            mapping["owner_keys"][0]["status"] = "revoked"
        case "unknown_key":
            lines = sig.read_bytes().splitlines()
            packet = bytearray(base64.b64decode(lines[1]))
            packet[2] ^= 1
            lines[1] = base64.b64encode(packet)
            sig.write_bytes(b"\n".join(lines))
        case "missing_signature":
            sig.unlink()
        case "malformed_signature":
            sig.write_bytes(b"synthetic wrong format")
        case "oversized_manifest":
            (directory / verification.MANIFEST_NAME).write_bytes(
                b"x" * (MAX_MANIFEST + 1)
            )
    if change in {"schema", "invalid", "revoked"}:
        policy_path.write_text(json.dumps(mapping))
    assert run_release(local_release, **options).code is code


def test_missing_minisign_executable(local_release, tmp_path):
    assert (
        run_release(local_release, minisign=tmp_path / "absent").code
        is Code.VERIFIER_UNAVAILABLE
    )


def test_missing_gh_executable(local_release, mock_verifiers, tmp_path):
    def missing(*args, **kwargs):
        if args[0][0] == str(TEST_TOOL):
            return subprocess.CompletedProcess(args[0], 0)
        raise FileNotFoundError

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(verification.subprocess, "run", missing)
        assert (
            run_release(local_release, gh=tmp_path / "absent").code
            is Code.VERIFIER_UNAVAILABLE
        )


@pytest.fixture
def minisign():
    tool = os.environ.get("KANAMI_TEST_MINISIGN")
    if tool is None:
        pytest.skip("set KANAMI_TEST_MINISIGN to an approved absolute verifier path")
    path = Path(tool)
    assert path.is_absolute() and path.is_file()
    return path


@pytest.mark.parametrize(
    ("replacement", "outcome"),
    [
        ("original", Code.ARTIFACT_MISSING),
        ("different_manifest", Code.INVALID_SIGNATURE),
        ("whitespace", Code.INVALID_SIGNATURE),
        ("crlf", Code.INVALID_SIGNATURE),
        ("damaged", Code.INVALID_SIGNATURE),
    ],
)
def test_real_minisign_cryptography(local_release, minisign, replacement, outcome):
    directory, _, _, template = local_release
    data = MANIFEST.read_bytes()
    sig = directory / verification.SIGNATURE_NAME
    match replacement:
        case "different_manifest":
            data = serialize_manifest(template)
        case "whitespace":
            data = b" " + data
        case "crlf":
            data = data.replace(b"\n", b"\r\n")
        case "damaged":
            rows = sig.read_bytes().splitlines()
            packet = bytearray(base64.b64decode(rows[1]))
            packet[-1] ^= 1
            rows[1] = base64.b64encode(packet)
            sig.write_bytes(b"\n".join(rows))
    (directory / verification.MANIFEST_NAME).write_bytes(data)
    if replacement == "original":
        (directory / template["artifacts"][0]["filename"]).unlink()
    assert run_release(local_release, minisign=minisign).code is outcome


def test_real_minisign_rejects_wrong_trusted_public_key(
    local_release, minisign, tmp_path
):
    directory, policy_path, _, _ = local_release
    secret = tmp_path / "one-time-test-key"
    public = tmp_path / "one-time-test-key.pub"
    try:
        subprocess.run(
            [str(minisign), "-G", "-W", "-p", str(public), "-s", str(secret)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        policy = json.loads(policy_path.read_bytes())
        packet = base64.b64decode(public.read_bytes().splitlines()[1])
        entry = policy["owner_keys"][0]
        key_id = bytes.fromhex(entry["key_id"])[::-1]
        entry["public_key"] = base64.b64encode(
            packet[:2] + key_id + packet[10:]
        ).decode()
        policy_path.write_text(json.dumps(policy))
        (directory / verification.MANIFEST_NAME).write_bytes(MANIFEST.read_bytes())
        assert (
            run_release(local_release, minisign=minisign).code is Code.INVALID_SIGNATURE
        )
    finally:
        secret.unlink(missing_ok=True)


def test_real_gh_offline_provenance(tmp_path):
    gh = os.environ.get("KANAMI_TEST_GH")
    fixture = os.environ.get("KANAMI_TEST_GH_FIXTURE")
    if gh is None or fixture is None:
        pytest.skip(
            "set KANAMI_TEST_GH and KANAMI_TEST_GH_FIXTURE for the pinned upstream fixture"
        )
    tool = Path(gh)
    data = Path(fixture)
    assert tool.is_absolute() and data.is_absolute()
    verification._preflight_gh(tool, tmp_path)
    asset = data / "github_provenance_demo-0.0.12-py3-none-any.whl"
    bundle = data / "github_provenance_demo-0.0.12-py3-none-any-bundle.jsonl"
    root = data / "trusted-root.jsonl"
    assert (
        hashlib.sha256(asset.read_bytes()).hexdigest()
        == "ae57936def59bc4c75edd3a837d89bcefc6d3a5e31d55a6fa7a71624f92c3c3b"
    )
    assert (
        hashlib.sha256(bundle.read_bytes()).hexdigest()
        == "4f8c096e38a0eee242574ab100d16701928605409225e59784a3636f742bb27e"
    )
    trusted = verification._provenance_results(
        tool, asset, bundle, root, "actions/attest-demo", tmp_path, "upstream"
    )
    vr = trusted[0]["verificationResult"]
    assert vr["signature"]["certificate"]["sourceRepositoryIdentifier"] == "763287532"
    assert vr["signature"]["certificate"]["runInvocationURI"].endswith(
        "/runs/8788389601/attempts/1"
    )
    assert (
        vr["statement"]["subject"][0]["digest"]["sha256"]
        == hashlib.sha256(asset.read_bytes()).hexdigest()
    )
    assert any(
        item["type"] == "TimestampAuthority" for item in vr["verifiedTimestamps"]
    )
    # The fixture has a publicly readable bundle but was signed for a private repo.
    # This shows real verifier output, not the public Kanami Rekor policy.
    damaged = tmp_path / "damaged.whl"
    damaged.write_bytes(asset.read_bytes() + b"x")
    with pytest.raises(verification._Rejected) as exc:
        verification._provenance_results(
            tool, damaged, bundle, root, "actions/attest-demo", tmp_path, "upstream"
        )
    assert exc.value.code is Code.INVALID_PROVENANCE
    malformed = tmp_path / "malformed.jsonl"
    malformed.write_text("invalid bundle")
    with pytest.raises(verification._Rejected) as exc:
        verification._provenance_results(
            tool, asset, malformed, root, "actions/attest-demo", tmp_path, "upstream"
        )
    assert exc.value.code is Code.INVALID_PROVENANCE


def test_shared_update_policy_cases():
    policy = parse_trust_policy(POLICY.read_bytes())
    vectors = json.loads((FIXTURES / "release_trust_v1.policy-cases.json").read_bytes())
    high_water = ReleaseIdentity(
        ProductVersion.parse_semver(vectors["high_water"]["version"]),
        vectors["high_water"]["manifest_sha256"],
    )
    for row in vectors["cases"]:
        digest = (
            high_water.manifest_sha256 if row["relation"] == "same_digest" else "b" * 64
        )
        identity = ReleaseIdentity(ProductVersion.parse_semver(row["version"]), digest)
        release = VerifiedRelease(
            identity,
            "1" * 40,
            policy.keys[0].key_id,
            policy.digest,
            NOW,
            compatibility=Compatibility(vectors["compatibility"]),
        )
        channel = ReleaseChannel(row["channel"])
        verdict = evaluate_update(
            release, policy, high_water, channel, NOW + row["age_seconds"]
        )
        assert verdict.value == row["expected"], row
        assert (
            evaluate_update(release, policy, None, channel, NOW).value
            == "stale_trust_state"
        )
        assert (
            evaluate_update(
                release, policy, high_water, channel, policy.expires_at
            ).value
            == "stale_trust_state"
        )
        changed = replace(policy, digest="c" * 64)
        assert (
            evaluate_update(release, changed, high_water, channel, NOW).value
            == "stale_verification"
        )


def test_real_gh_public_rekor_and_branch_rejection(tmp_path):
    gh = os.environ.get("KANAMI_TEST_GH")
    fixture = os.environ.get("KANAMI_TEST_GH_PUBLIC_FIXTURE")
    if gh is None or fixture is None:
        pytest.skip(
            "set KANAMI_TEST_GH and KANAMI_TEST_GH_PUBLIC_FIXTURE for the CLI release evidence"
        )
    tool = Path(gh)
    data = Path(fixture)
    assert tool.is_absolute() and data.is_absolute()
    verification._preflight_gh(tool, tmp_path)
    asset = data / "gh_2.108.0_linux_amd64.tar.gz"
    bundle = data / "gh-release-bundles.jsonl"
    root = data / "upstream-trusted-root.jsonl"
    digest = "09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e"
    with asset.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == digest
    trusted = verification._provenance_results(
        tool, asset, bundle, root, "cli/cli", tmp_path, "upstream"
    )
    result = trusted[0]["verificationResult"]
    certificate = result["signature"]["certificate"]
    assert certificate["sourceRepositoryIdentifier"] == "212613049"
    assert certificate["sourceRepositoryRef"] == "refs/heads/trunk"
    assert certificate["sourceRepositoryVisibilityAtSigning"] == "public"
    assert any(item["type"] == "Tlog" for item in result["verifiedTimestamps"])
    manifest_asset = {"id": "application", "filename": asset.name, "sha256": digest}
    manifest = {
        "metadata": {
            "tag": "v2.108.0",
            "git_sha": certificate["sourceRepositoryDigest"],
        },
        "build": {"run_id": "49898843460", "attempt": 3},
        "artifacts": [manifest_asset],
    }
    policy = replace(
        parse_trust_policy(POLICY.read_bytes()),
        repository="cli/cli",
        repository_id="212613049",
        workflow=".github/workflows/deployment.yml",
    )
    with pytest.raises(verification._Rejected) as exc:
        verification._check_claims(trusted, manifest_asset, manifest, policy)
    assert exc.value.code is Code.PROVENANCE_IDENTITY_MISMATCH


@pytest.mark.parametrize(
    "classification", ["compatible", "unknown", "incompatible", None]
)
def test_eligibility_uses_signed_manifest_compatibility(
    local_release, mock_verifiers, classification
):
    directory, policy_path, _, manifest = local_release
    metadata = manifest["metadata"]
    if classification is None:
        metadata.pop("compatibility", None)
    else:
        metadata["compatibility"] = classification
    save_manifest(local_release)
    manifest_path = directory / verification.MANIFEST_NAME
    before = manifest_path.read_bytes()
    result = run_release(local_release)
    assert result.code is Code.VERIFIED
    release = result.release
    assert release.identity.manifest_sha256 == hashlib.sha256(before).hexdigest()
    signed_metadata = ReleaseMetadata.from_mapping(parse_manifest(before)["metadata"])
    # Simulate different metadata becoming visible after verification. The pure
    # evaluator only receives the result bound to the original manifest.
    metadata["compatibility"] = (
        "unknown" if classification == "compatible" else "compatible"
    )
    save_manifest(local_release)
    assert manifest_path.read_bytes() != before
    policy = parse_trust_policy(policy_path.read_bytes())
    high_water = ReleaseIdentity(ProductVersion.parse_semver("0.1.0"), "0" * 64)
    expected = select_update(
        high_water.version, [signed_metadata], ReleaseChannel.STABLE
    )
    actual = evaluate_update(release, policy, high_water, ReleaseChannel.STABLE, NOW)
    assert actual.value == ("eligible" if expected else "compatibility_required")
    assert release.compatibility is signed_metadata.compatibility


@pytest.mark.parametrize("case", ["duplicate", "conflict", "alias", "duplicate_entry"])
def test_mock_rejects_ambiguous_provenance(local_release, mock_verifiers, case):
    _, fault = mock_verifiers
    first, second, _ = local_release[3]["artifacts"]
    if case == "duplicate_entry":
        record = verified_mock_claims(first)
        fault["stdout"] = json.dumps([record, record]).encode()
    else:
        second_subject = {
            "name": first["filename"],
            "digest": {"sha256": first["sha256"]},
        }
        if case == "conflict":
            second_subject["digest"]["sha256"] = second["sha256"]
        if case == "alias":
            second_subject["name"] = second["filename"]
        fault["mutate"] = lambda result: result["statement"]["subject"].append(
            second_subject
        )
    assert run_release(local_release).code is Code.INVALID_PROVENANCE


def test_mock_allows_unrelated_subjects(local_release, mock_verifiers):
    _, fault = mock_verifiers
    fault["mutate"] = lambda result: result["statement"]["subject"].append(
        {
            "name": "unrelated.bin",
            "digest": {"sha256": result["statement"]["subject"][0]["digest"]["sha256"]},
        }
    )
    assert run_release(local_release).code is Code.VERIFIED


@pytest.mark.parametrize("repeat_subject", [False, True])
def test_mock_accepts_consistent_verified_statements(
    local_release, mock_verifiers, repeat_subject
):
    _, fault = mock_verifiers
    _, second, _ = local_release[3]["artifacts"]

    def records(asset, matching):
        separate = verified_mock_claims(asset if repeat_subject else second)
        separate["verificationResult"]["statement"]["subject"].append(
            {"name": "unrelated.bin", "digest": {"sha256": asset["sha256"]}}
        )
        return [matching, separate]

    fault["records"] = records
    assert run_release(local_release).code is Code.VERIFIED


@pytest.mark.parametrize("matching_first", [False, True])
@pytest.mark.parametrize("conflict_on_current_payload", [False, True])
def test_mock_rejects_inconsistent_verified_statements(
    local_release, mock_verifiers, matching_first, conflict_on_current_payload
):
    _, fault = mock_verifiers
    first, second, _ = local_release[3]["artifacts"]
    declared = first if conflict_on_current_payload else second

    def records(asset, matching):
        if asset != first:
            return [matching]
        matching_subjects = matching["verificationResult"]["statement"]["subject"]
        if declared != asset:
            matching_subjects.extend(
                verified_mock_claims(declared)["verificationResult"]["statement"][
                    "subject"
                ]
            )
        conflict = verified_mock_claims(declared | {"sha256": "0" * 64})
        conflict["verificationResult"]["statement"]["subject"].append(
            {"name": "unrelated.bin", "digest": {"sha256": asset["sha256"]}}
        )
        return [matching, conflict] if matching_first else [conflict, matching]

    fault["records"] = records
    result = run_release(local_release)
    assert result.code is Code.INVALID_PROVENANCE
    assert result.release is None


def test_mock_requires_verified_subject_for_every_payload(
    local_release, mock_verifiers
):
    _, fault = mock_verifiers
    _, second, _ = local_release[3]["artifacts"]

    def records(asset, matching):
        if asset == second:
            subject = matching["verificationResult"]["statement"]["subject"][0]
            subject["name"] = "unrelated.bin"
        return [matching]

    fault["records"] = records
    result = run_release(local_release)
    assert result.code is Code.PROVENANCE_SUBJECT_MISMATCH
    assert result.artifact_id == second["id"]


def test_mock_out_of_policy_identity_cannot_supply_a_binding(
    local_release, mock_verifiers
):
    _, fault = mock_verifiers

    def records(asset, matching):
        outside_policy = verified_mock_claims(asset)
        result = outside_policy["verificationResult"]
        result["signature"]["certificate"]["sourceRepositoryIdentifier"] = "123456790"
        result["statement"]["subject"][0]["digest"]["sha256"] = "0" * 64
        return [outside_policy, matching]

    fault["records"] = records
    assert run_release(local_release).code is Code.VERIFIED


def test_mock_uses_verified_output_as_claims_source(local_release, mock_verifiers):
    directory, _, _, manifest = local_release
    _, fault = mock_verifiers
    first = manifest["artifacts"][0]
    raw_record = verified_mock_claims(first | {"sha256": "0" * 64})
    raw_data = (json.dumps(raw_record) + "\n").encode()
    bundle = manifest["build"]["provenance_bundle"]
    (directory / bundle["filename"]).write_bytes(raw_data)
    bundle.update(size=len(raw_data), sha256=hashlib.sha256(raw_data).hexdigest())
    save_manifest(local_release)

    assert run_release(local_release).code is Code.VERIFIED
    fault["gh"] = 1
    assert run_release(local_release).code is Code.INVALID_PROVENANCE


@pytest.mark.parametrize(
    ("version", "code"),
    [
        (2, Code.UNSUPPORTED_SCHEMA),
        (True, Code.INVALID_POLICY),
        ("2", Code.INVALID_POLICY),
    ],
)
def test_policy_discriminator_precedes_v1_shape(
    local_release, mock_verifiers, version, code
):
    path = local_release[1]
    mapping = json.loads(path.read_bytes())
    path.write_text(
        json.dumps(mapping | {"policy_version": version, "added_field": None})
    )
    assert run_release(local_release).code is code
    assert mock_verifiers[0] == []


def test_pinned_trust_root_requires_final_lf(local_release, mock_verifiers):
    _, policy_path, root_path, _ = local_release
    without_lf = ROOT.rstrip(b"\n")
    root_path.write_bytes(without_lf)
    mapping = json.loads(policy_path.read_bytes())
    mapping["provenance"]["trusted_root_sha256"] = hashlib.sha256(
        without_lf
    ).hexdigest()
    policy_path.write_text(json.dumps(mapping))
    assert run_release(local_release).code is Code.POLICY_MISMATCH
    assert len(mock_verifiers[0]) == 1
    assert root_path.read_bytes() == without_lf


@pytest.mark.parametrize(
    "version",
    [b"gh version 2.46.0 (2025-01-13)\n", b"gh version 2.108.0-pre\n", b"garbage", b""],
)
def test_incompatible_gh_preflight(local_release, mock_verifiers, version):
    calls, fault = mock_verifiers
    fault["version"] = version
    assert run_release(local_release).code is Code.VERIFIER_UNAVAILABLE
    assert len(calls) == 2 and calls[-1][1:] == ["--version"]
