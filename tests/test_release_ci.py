"""Release CI integration gates with synthetic inputs."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import textwrap
from importlib import import_module
from pathlib import Path
from zipfile import ZipFile

import pytest

from discord_stats_bot.versioning import ProductVersion

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40
WORKFLOW = ROOT / ".github/workflows/release-ci.yml"


@pytest.fixture
def ci(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return import_module("release_ci")


@pytest.fixture
def dispatch(ci):
    version = ProductVersion.parse_semver("1.2.3-beta.1")
    ref = f"refs/tags/{version.tag}"
    data = json.loads(
        (ROOT / "tests/fixtures/release_metadata_v1.example.json").read_bytes()
    )
    data.update(
        version=str(version), tag=version.tag, classification="beta", git_sha=SHA
    )
    env = {
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": ci.REPOSITORY,
        "GITHUB_REPOSITORY_ID": ci.REPOSITORY_ID,
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": ref,
        "GITHUB_WORKFLOW_REF": f"{ci.REPOSITORY}/{ci.WORKFLOW}@{ref}",
        "GITHUB_SHA": SHA,
        "GITHUB_WORKFLOW_SHA": SHA,
        "GITHUB_ACTOR": "lDiestrol",
        "GITHUB_TRIGGERING_ACTOR": "lDiestrol",
    }
    inputs = {
        "mode": "tagged-provenance",
        "expected_sha": SHA,
        "profile": ci.PROFILE["id"],
        "metadata": json.dumps(data),
    }
    return env, inputs, (ci.PACKAGE, version)


@pytest.mark.parametrize("version_text", ["1.2.3", "1.2.3-beta.1", "1.2.3-rc.2"])
def test_accepts_canonical_tag_modes(ci, dispatch, version_text):
    env, inputs, _ = dispatch
    version = ProductVersion.parse_semver(version_text)
    data = json.loads(inputs["metadata"])
    data.update(
        version=str(version), tag=version.tag, classification=version.stage.name.lower()
    )
    inputs["metadata"] = json.dumps(data)
    update_ref(ci, env, f"refs/tags/{version.tag}")
    assert (
        ci.check_source(env, inputs, SHA, (ci.PACKAGE, version), SHA)
        == "tagged-provenance"
    )


def update_ref(ci, env, ref):
    env["GITHUB_REF"] = ref
    env["GITHUB_WORKFLOW_REF"] = f"{ci.REPOSITORY}/{ci.WORKFLOW}@{ref}"


@pytest.mark.parametrize(
    ("key", "value", "code"),
    [
        ("GITHUB_SERVER_URL", "https://example.test", "unexpected_repository"),
        ("GITHUB_REPOSITORY_ID", "42", "unexpected_repository"),
        ("GITHUB_EVENT_NAME", "push", "unexpected_trigger"),
        ("GITHUB_WORKFLOW_REF", "different-workflow", "unexpected_workflow"),
        ("GITHUB_WORKFLOW_SHA", "b" * 40, "source_sha_mismatch"),
        ("GITHUB_TRIGGERING_ACTOR", "other-user", "owner_dispatch_required"),
        ("profile", "other-profile", "unsupported_profile"),
        ("expected_sha", "b" * 40, "source_sha_mismatch"),
        ("metadata", '{"tag":"v1","tag":"v2"}', "invalid_release_metadata"),
        ("mode", "other-mode", "unsupported_mode"),
    ],
)
def test_dispatch_fails_closed(ci, dispatch, key, value, code):
    env, inputs, package = dispatch
    (env if key.startswith("GITHUB_") else inputs)[key] = value
    with pytest.raises(ci.GateError, match=code):
        ci.check_source(env, inputs, SHA, package, SHA)


@pytest.mark.parametrize(
    ("ref", "code"),
    [
        ("refs/tags/1.2.3", "invalid_tag"),
        ("refs/tags/v01.2.3", "invalid_tag"),
        ("refs/tags/v1.2.3-alpha.1", "unsupported_classification"),
        ("refs/tags/v1.2.4", "release_version_mismatch"),
        ("refs/heads/beta", "unexpected_source_ref"),
    ],
)
def test_exact_tag_gate(ci, dispatch, ref, code):
    env, inputs, package = dispatch
    update_ref(ci, env, ref)
    with pytest.raises(ci.GateError, match=code):
        ci.check_source(env, inputs, SHA, package, SHA)


def test_metadata_source_matches_build(ci, dispatch):
    env, inputs, package = dispatch
    data = json.loads(inputs["metadata"])
    inputs["metadata"] = json.dumps({**data, "git_sha": "b" * 40})
    with pytest.raises(ci.GateError, match="metadata_source_sha_mismatch"):
        ci.check_source(env, inputs, SHA, package, SHA)


def test_package_version_and_peeled_tag_match(ci, dispatch):
    env, inputs, package = dispatch
    with pytest.raises(ci.GateError, match="release_version_mismatch"):
        ci.check_source(env, inputs, SHA, (ci.PACKAGE, ProductVersion(0, 1, 0)), SHA)
    with pytest.raises(ci.GateError, match="tag_source_sha_mismatch"):
        ci.check_source(env, inputs, SHA, package, "b" * 40)


def raw_metadata_with_extension(metadata, extension):
    data = json.loads(metadata)
    raw = json.dumps(data, ensure_ascii=False)
    return raw.replace(
        '{"schema_version"',
        '{"extension": ' + extension + ', "schema_version"',
        1,
    )


def raw_metadata_with_number(inputs, number):
    return raw_metadata_with_extension(
        inputs["metadata"], '{"nested": [true, null, ' + str(number) + "]}"
    )


def test_tagged_gate_accepts_manifest_compatible_extensions(ci, dispatch):
    env, inputs, package = dispatch
    data = json.loads(inputs["metadata"])
    data["extension"] = {
        "bounds": [2**53 - 1, [-(2**53 - 1), 0, True, None]],
        "nested": {"label": "ok"},
    }
    inputs["metadata"] = json.dumps(data, ensure_ascii=False)
    original = inputs["metadata"]
    assert ci.check_source(env, inputs, SHA, package, SHA) == "tagged-provenance"
    assert inputs["metadata"] == original


@pytest.mark.parametrize(
    "number",
    [
        "1.5",
        "1.0",
        "1e0",
        "1e-999",
        str(2**53),
        str(-(2**53)),
        "NaN",
        "Infinity",
        "-Infinity",
    ],
)
def test_tagged_gate_rejects_manifest_incompatible_metadata(ci, dispatch, number):
    env, inputs, package = dispatch
    inputs["metadata"] = raw_metadata_with_number(inputs, number)
    with pytest.raises(ci.GateError, match="invalid_release_metadata"):
        ci.check_source(env, inputs, SHA, package, SHA)


@pytest.mark.parametrize(
    ("valid_extension", "invalid_extension"),
    [
        (
            '{"nested": {"dup": 1}}',
            '{"nested": {"dup": 1, "dup": 2}}',
        ),
        (
            '{"\\u043a\\u043b\\u044e\\u0447": "value"}',
            '{"\\ud800": "value"}',
        ),
        (
            '{"key": "\\u0437\\u043d\\u0430\\u0447\\u0435\\u043d\\u0438\\u0435"}',
            '{"key": "\\ud800"}',
        ),
    ],
    ids=["nested-duplicate-key", "lone-surrogate-key", "lone-surrogate-value"],
)
def test_tagged_gate_rejects_malformed_json_extensions(
    ci, dispatch, valid_extension, invalid_extension
):
    env, inputs, package = dispatch
    base = inputs["metadata"]
    inputs["metadata"] = raw_metadata_with_extension(base, valid_extension)
    assert ci.check_source(env, inputs, SHA, package, SHA) == "tagged-provenance"
    inputs["metadata"] = raw_metadata_with_extension(base, invalid_extension)
    with pytest.raises(ci.GateError) as exc:
        ci.check_source(env, inputs, SHA, package, SHA)
    assert exc.value.code == "invalid_release_metadata"


def test_complete_release_requires_lifecycle(ci, dispatch):
    env, inputs, package = dispatch
    with pytest.raises(ci.GateError, match="missing_lifecycle"):
        ci.check_source(env, {**inputs, "mode": "prepare"}, SHA, package, SHA)


def test_complete_release_cli_reports_missing_lifecycle(
    ci, dispatch, tmp_path, monkeypatch, capsys
):
    env, inputs, package = dispatch
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"inputs": {**inputs, "mode": "prepare"}}))
    for key, value in {**env, "GITHUB_EVENT_PATH": str(event)}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(ci, "git_output", lambda *_: SHA)
    monkeypatch.setattr(ci, "project_identity", lambda *_: package)
    monkeypatch.setattr(
        ci.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, SHA)
    )
    monkeypatch.setattr(sys, "argv", ["release_ci.py"])
    assert ci.main() == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert json.loads(output.err) == {"status": "blocked", "code": "missing_lifecycle"}


def test_engineering_is_limited_to_explicit_branches(ci, dispatch):
    env, inputs, package = dispatch
    inputs.update(mode="engineering", metadata="")
    update_ref(ci, env, "refs/heads/feature/example")
    assert ci.check_source(env, inputs, SHA, package) == "engineering"
    update_ref(ci, env, "refs/tags/v1.2.3-beta.1")
    with pytest.raises(ci.GateError, match="unexpected_source_ref"):
        ci.check_source(env, inputs, SHA, package)


@pytest.fixture
def output(ci, tmp_path, monkeypatch):
    builder = import_module("build_release")
    source = tmp_path / "source"
    layout = tmp_path / "layout"
    directory = tmp_path / "output"
    directory.mkdir()
    (source / "migrations/versions").mkdir(parents=True)
    (source / "pyproject.toml").write_text(
        '[project]\nname = "discord-stats-bot"\nversion = "1.2.3"\n'
    )
    for resource in (
        "alembic.ini",
        *builder.RELEASE_LICENSE_FILES,
        "migrations/env.py",
        "migrations/script.py.mako",
    ):
        path = source / resource
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{resource}\n")
    (source / "migrations/versions/test.py").write_text(
        'revision: str = "sample"\ndown_revision: str | None = None\n'
    )
    for file in source.rglob("*"):
        if file.is_file() and file.name != "pyproject.toml":
            copy = layout / file.relative_to(source)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(file.read_bytes())
    (layout / "requirements.lock").touch()
    wheelhouse = layout / "wheelhouse"
    wheelhouse.mkdir()
    app = wheelhouse / "discord_stats_bot-1.2.3-py3-none-any.whl"
    info = "discord_stats_bot-1.2.3.dist-info"
    files = {
        f"{info}/METADATA": (
            "Metadata-Version: 2.4\nName: discord-stats-bot\nVersion: 1.2.3\n"
            "Author: lDiestrol\nLicense-Expression: AGPL-3.0-only\n"
            "License-File: LICENSE\nLicense-File: LICENSE-MIT\nLicense-File: NOTICE\n"
        ).encode(),
        f"{info}/licenses/LICENSE": (source / "LICENSE").read_bytes(),
        f"{info}/licenses/LICENSE-MIT": (source / "LICENSE-MIT").read_bytes(),
        f"{info}/licenses/NOTICE": (source / "NOTICE").read_bytes(),
        "discord_stats_bot/_source_revision.txt": f"{SHA}\n".encode(),
    }
    with ZipFile(app, "w") as wheel:
        wheel.writestr(f"{info}/licenses/", b"")
        rows = []
        for path, contents in files.items():
            wheel.writestr(path, contents)
            digest = base64.urlsafe_b64encode(hashlib.sha256(contents).digest())
            rows.append(
                f"{path},sha256={digest.decode().rstrip('=')},{len(contents)}\n"
            )
        wheel.writestr(f"{info}/RECORD", "".join(rows) + f"{info}/RECORD,,\n")
    archive = directory / "kanami-1.2.3-debian13-amd64.tar.gz"
    epoch = 0
    builder.pack(layout, archive, epoch)
    sbom = directory / ci.SBOM
    ci.write_sbom(sbom, ci.describe_file(archive), [app], app, epoch)
    builder.write_json(
        directory / ci.INVENTORY,
        {
            "kind": "kanami-engineering-inventory",
            "inventory_version": 1,
            "commit": SHA,
            "version": "1.2.3",
            "profile": ci.PROFILE,
            "source_alembic_heads": None,
            "target_alembic_head": "sample",
            "artifacts": [ci.describe_file(archive), ci.describe_file(sbom)],
            "wheels": [ci.describe_file(app)],
            "missing_release_evidence": ["lifecycle", "provenance", "authorization"],
        },
    )
    monkeypatch.setattr(ci, "export_source", lambda *_: source)
    monkeypatch.setattr(ci, "git_output", lambda *_: str(epoch))
    monkeypatch.setattr(ci, "verify_offline_install", lambda *_: None)
    return directory, archive, layout


def test_verify_engineering_fixture(ci, output, tmp_path):
    directory, archive, _ = output
    artifacts, app = ci.verify_engineering(directory, SHA, tmp_path / "verify")
    assert [item["filename"] for item in artifacts] == [archive.name, ci.SBOM]
    assert app.name == "discord_stats_bot-1.2.3-py3-none-any.whl"
    sbom = json.loads((directory / ci.SBOM).read_bytes())
    assert sbom["packages"][0]["licenseDeclared"] == "NOASSERTION"
    assert sbom["packages"][1]["licenseDeclared"] == "AGPL-3.0-only"
    assert sbom["packages"][1]["copyrightText"] == "Copyright (c) 2026 lDiestrol"
    assert "hasExtractedLicensingInfos" not in sbom


@pytest.mark.parametrize("asset", ["archive", "sbom"])
def test_missing_engineering_asset(ci, output, tmp_path, asset):
    directory, archive, _ = output
    (archive if asset == "archive" else directory / ci.SBOM).unlink()
    with pytest.raises(ValueError, match="Unexpected engineering output files"):
        ci.verify_engineering(directory, SHA, tmp_path / "verify")


@pytest.mark.parametrize("mutation", ["size", "sha256", "duplicate", "filename"])
def test_invalid_inventory(ci, output, tmp_path, mutation):
    directory, _, _ = output
    path = directory / ci.INVENTORY
    data = json.loads(path.read_bytes())
    if mutation == "duplicate":
        data["wheels"].append(data["wheels"][0])
    elif mutation == "filename":
        data["wheels"][0]["filename"] = "../invalid.whl"
    else:
        data["artifacts"][0][mutation] = 1 if mutation == "size" else "0" * 64
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        ci.verify_engineering(directory, SHA, tmp_path / "verify")


@pytest.mark.parametrize("missing", ["migrations/env.py", "LICENSE-MIT", "NOTICE"])
def test_archive_must_contain_resources(ci, output, tmp_path, missing):
    directory, archive, layout = output
    (layout / missing).unlink()
    import_module("build_release").pack(layout, archive, 0)
    path = directory / ci.INVENTORY
    data = json.loads(path.read_bytes())
    data["artifacts"][0] = ci.describe_file(archive)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unexpected application archive members"):
        ci.verify_engineering(directory, SHA, tmp_path / "verify")


@pytest.mark.parametrize("defect", ["license", "misspelled-extracted-licenses"])
def test_sbom_is_bound_to_actual_payload(ci, output, tmp_path, defect):
    directory, _, _ = output
    sbom = directory / ci.SBOM
    data = json.loads(sbom.read_bytes())
    if defect == "license":
        data["packages"][1]["licenseDeclared"] = "MIT"
    else:
        data["hasExtractedLicensingInfo"] = []
    sbom.write_text(json.dumps(data))
    path = directory / ci.INVENTORY
    inventory = json.loads(path.read_bytes())
    inventory["artifacts"][1] = ci.describe_file(sbom)
    path.write_text(json.dumps(inventory))
    with pytest.raises(ValueError, match="SPDX 2.3 output differs"):
        ci.verify_engineering(directory, SHA, tmp_path / "verify")


@pytest.mark.parametrize(
    ("member", "change", "error"),
    [
        ("METADATA", lambda raw: raw.replace(b"AGPL-3.0-only", b"MIT"), "metadata"),
        ("METADATA", lambda raw: raw.replace(b"lDiestrol", b"other"), "attribution"),
        ("licenses/LICENSE", lambda raw: raw + b"edited", "wheel contents"),
        ("licenses/LICENSE-MIT", lambda raw: None, "license files"),
        ("_source_revision.txt", lambda raw: b"f" * 40 + b"\n", "wheel contents"),
        ("RECORD", lambda raw: b"", "wheel RECORD"),
    ],
)
def test_release_ci_rejects_bad_wheel_even_with_recomputed_inventory(
    ci, output, tmp_path, member, change, error
):
    directory, archive, layout = output
    builder = import_module("build_release")
    (app,) = (layout / "wheelhouse").glob("*.whl")
    with ZipFile(app) as wheel:
        files = {path: wheel.read(path) for path in wheel.namelist()}
    with ZipFile(app, "w") as wheel:
        for path, contents in files.items():
            data = change(contents) if path.endswith(f"/{member}") else contents
            if data is not None:
                wheel.writestr(path, data)
    builder.pack(layout, archive, 0)
    sbom = directory / ci.SBOM
    ci.write_sbom(sbom, ci.describe_file(archive), [app], app, 0)
    inventory = directory / ci.INVENTORY
    data = json.loads(inventory.read_bytes())
    data["artifacts"] = [ci.describe_file(archive), ci.describe_file(sbom)]
    data["wheels"] = [ci.describe_file(app)]
    builder.write_json(inventory, data)
    with pytest.raises(ValueError, match=error):
        ci.verify_engineering(directory, SHA, tmp_path / "verify")


def test_verified_wheel_copy_and_subject_outputs(ci, output, tmp_path, monkeypatch):
    directory, archive, layout = output
    copied = tmp_path / "copied"
    outputs = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "release_ci.py",
            "--revision",
            SHA,
            "--verify-engineering",
            str(directory),
            "--copy-app-wheel",
            str(copied),
        ],
    )
    assert ci.main() == 0
    (app,) = copied.iterdir()
    assert app.read_bytes() == (layout / "wheelhouse" / app.name).read_bytes()
    assert f"app_wheel_sha256={ci.describe_file(app)['sha256']}" in outputs.read_text()
    assert "app_wheel_version=1.2.3\n" in outputs.read_text()
    assert (
        f"{ci.describe_file(archive)['sha256']}  {archive.name}" in outputs.read_text()
    )


def step_text(identifier):
    # Read the workflow's literal Bash without adding a YAML test dependency.
    steps = re.split(r"^      - name: ", WORKFLOW.read_text(), flags=re.MULTILINE)
    (step,) = [step for step in steps if f"        id: {identifier}\n" in step]
    return step


def run_step(identifier, cwd, env):
    run = step_text(identifier).split("\n        run: ", 1)[1]
    if run.startswith("|\n"):
        block = re.match(r"(?m)\|\n((?: {10}[^\n]*\n|\n)+)", run)
        assert block is not None
        run = textwrap.dedent(block[1])
    environment = {
        **os.environ,
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
        **env,
    }
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", run],
        cwd=cwd,
        env={key: value for key, value in environment.items() if value is not None},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def source_fixture(tmp_path, dispatch):
    origin = tmp_path / "origin"
    checkout = tmp_path / "checkout"
    origin.mkdir()
    checkout.mkdir()
    env, _, _ = dispatch
    identity = {
        "GIT_AUTHOR_NAME": "Fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }

    def git(directory, *args, data=None):
        return subprocess.check_output(
            ["git", *args],
            cwd=directory,
            input=data,
            text=True,
            env={**os.environ, **identity},
        ).strip()

    git(origin, "init", "--quiet", "--initial-branch=fixture", "--object-format=sha1")
    scripts = origin / "scripts"
    scripts.mkdir()
    helper = scripts / "release_ci.py"
    commits = []
    for marker in ("A", "B"):
        helper.write_text(f"from pathlib import Path\nPath('ran-{marker}').touch()\n")
        git(origin, "add", "scripts/release_ci.py")
        tree = git(origin, "write-tree")
        parents = ("-p", commits[-1]) if commits else ()
        commits.append(git(origin, "commit-tree", tree, *parents, "-m", marker))
    a, b = commits
    git(checkout, "init", "--quiet", "--initial-branch=fixture", "--object-format=sha1")
    git(checkout, "remote", "add", "origin", origin.as_uri())
    return git, env, origin, checkout, a, b


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("moved-branch", ""),
        ("engineering", ""),
        ("moved-tag", "tag_source_sha_mismatch"),
        ("wrong-head", "checkout_sha_mismatch"),
        ("missing-tag", "tag_fetch_failed"),
        ("lightweight", ""),
        ("annotated", ""),
        ("wrong-annotated", "tag_source_sha_mismatch"),
        ("malformed-sha", "source_sha_mismatch"),
        ("wrong-expected-sha", "source_sha_mismatch"),
        ("wrong-repository", "unexpected_repository"),
        ("noncanonical-tag", "invalid_tag"),
    ],
)
def test_bootstrap_source_gate(source_fixture, case, diagnostic):
    git, env, origin, checkout, a, b = source_fixture
    ref = "refs/tags/v1.2.3"
    mode = "tagged-provenance"
    if case in {"moved-branch", "engineering", "wrong-head"}:
        ref = "refs/heads/feature/example"
        mode = "engineering"
        git(origin, "update-ref", ref, a)
    if case in {"lightweight", "moved-tag", "annotated", "wrong-annotated"}:
        tag_target = b if case == "wrong-annotated" else a
        if case in {"annotated", "wrong-annotated"}:
            tag_target = git(
                origin,
                "mktag",
                data=(
                    f"object {tag_target}\ntype commit\ntag v1.2.3\n"
                    "tagger Fixture <fixture@example.invalid> 1700000000 +0000\n\n"
                    "Fixture tag\n"
                ),
            )
        git(origin, "update-ref", ref, tag_target)
    if case in {"moved-tag", "moved-branch"}:
        git(origin, "update-ref", ref, b, a)
    if case == "missing-tag":
        git(origin, "update-ref", f"{ref}-other", a)
    if case == "noncanonical-tag":
        ref = "refs/tags/v01.2.3"
        git(origin, "update-ref", ref, a)

    workflow = WORKFLOW.read_text()
    checkout_step, next_steps = workflow.split("      - name: Check out", 1)[1].split(
        "\n      - name:", 1
    )
    assert "ref: ${{ github.sha }}" in checkout_step
    assert "id: source\n" in next_steps.split("\n      - name:", 1)[0]
    assert "        if:" not in step_text("dispatch")
    assert workflow.index("id: source") < workflow.index("id: dispatch")
    # Fetch the workflow's SHA input using equivalent shallow Git operations.
    git(
        checkout,
        "fetch",
        "--depth=1",
        "--no-tags",
        "origin",
        b if case == "wrong-head" else a,
    )
    git(checkout, "checkout", "--detach", "FETCH_HEAD")
    assert git(checkout, "rev-parse", "--is-shallow-repository") == "true"
    env.update(
        GITHUB_SHA=a,
        GITHUB_WORKFLOW_SHA=a,
        GITHUB_REF=ref,
        GITHUB_WORKFLOW_REF=f"{env['GITHUB_REPOSITORY']}/.github/workflows/release-ci.yml@{ref}",
        EXPECTED_SHA={"malformed-sha": "x", "wrong-expected-sha": b}.get(case, a),
        MODE=mode,
    )
    if case == "wrong-repository":
        env["GITHUB_REPOSITORY_ID"] = "42"
    # Normal Actions success gating makes the next step conditional on this status.
    result = run_step("source", checkout, env)
    assert not list(checkout.glob("ran-*"))
    if result.returncode == 0:
        helper = run_step("dispatch", checkout, env)
        assert helper.returncode == 0, helper.stderr
    assert not (checkout / "ran-B").exists()
    if diagnostic:
        assert result.returncode == 2, result.stderr
        assert diagnostic in result.stderr
        assert not (checkout / "ran-A").exists()
    else:
        assert result.returncode == 0, result.stderr
        assert (checkout / "ran-A").is_file()
        assert git(checkout, "rev-parse", "HEAD") == a
        if mode == "tagged-provenance":
            assert git(checkout, "rev-parse", f"{ref}^{{commit}}") == a


@pytest.mark.parametrize(
    ("producer", "consumer", "override", "allowed"),
    [
        ("1", "1", {}, True),
        ("1", "2", {}, False),
        ("1", "1", {"PRODUCER_ATTEMPT": None}, False),
        ("1", "1", {"PRODUCER_ATTEMPT": ""}, False),
        ("1", "1", {"PRODUCER_ATTEMPT": "01"}, False),
        ("1", "1", {"PRODUCER_ATTEMPT": "invalid"}, False),
        ("2", "2", {}, True),
        ("1", "1", {"PRODUCER_RUN_ID": "43"}, False),
        ("1", "1", {"PRODUCER_SHA": "b" * 40}, False),
    ],
)
def test_producer_identity_gates_attestation(
    tmp_path, producer, consumer, override, allowed
):
    outputs = tmp_path / "outputs"
    env = {
        "GITHUB_RUN_ATTEMPT": producer,
        "GITHUB_RUN_ID": "42",
        "GITHUB_SHA": SHA,
        "GITHUB_OUTPUT": str(outputs),
        "RUNNER_TEMP": str(tmp_path),
        "CHECKSUMS": f"{'a' * 64}  kanami-1.2.3-debian13-amd64.tar.gz\n{'b' * 64}  kanami.spdx.json",
    }
    recorded = run_step("producer", tmp_path, env)
    assert recorded.returncode == 0, recorded.stderr
    for line in outputs.read_text().splitlines():
        key, value = line.split("=", 1)
        env[f"PRODUCER_{key.upper()}"] = value
    env.update(GITHUB_RUN_ATTEMPT=consumer, **override)
    result = run_step("subjects", tmp_path, env)
    workflow = WORKFLOW.read_text()
    assert "needs: build" in workflow
    assert workflow.index("id: subjects") < workflow.index("uses: actions/attest@")
    assert "        if:" not in step_text("provenance")
    assert "continue-on-error:" not in workflow
    names = re.findall(r"^          name: (kanami-.*)$", workflow, re.MULTILINE)
    suffix = "-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}"
    assert names == [f"kanami-engineering{suffix}", f"kanami-tagged-evidence{suffix}"]
    subjects = tmp_path / "kanami-subjects.sha256"
    if allowed:
        assert result.returncode == 0, result.stderr
        assert subjects.read_text() == env["CHECKSUMS"] + "\n"
    else:
        assert result.returncode == 2, result.stderr
        assert "Re-run all jobs or start a newly approved dispatch." in result.stderr
        assert not subjects.exists()


@pytest.mark.parametrize(
    ("defect", "diagnostic"),
    [
        (None, ""),
        ("missing-module", "No module named 'discord_stats_bot.release_manifest'"),
        ("metadata-only", "No module named 'discord_stats_bot'"),
        ("editable", "Application distribution is editable"),
        ("wrong-version", "version differs"),
    ],
)
def test_wheel_imports_ignore_source_checkout(tmp_path, defect, diagnostic):
    wheel = tmp_path / "discord_stats_bot-1.2.3-py3-none-any.whl"
    info = "discord_stats_bot-1.2.3.dist-info"
    modules = {
        "discord_stats_bot/__init__.py": "",
        "discord_stats_bot/versioning.py": "",
        "discord_stats_bot/release_manifest.py": "",
        "discord_stats_bot/release_metadata.py": "",
        "discord_stats_bot/release_verification.py": "",
        "discord_stats_bot/main.py": "def main(): pass\n",
        "discord_stats_bot/web/__init__.py": "",
        "discord_stats_bot/web/main.py": "def main(): pass\n",
    }
    source = tmp_path / "src"
    for path in modules:
        shadow = source / path
        shadow.parent.mkdir(parents=True, exist_ok=True)
        shadow.write_text("raise AssertionError('checkout code imported')\n")
    # Also exercise a conflicting package in the subprocess working directory.
    (tmp_path / "discord_stats_bot").mkdir()
    (tmp_path / "discord_stats_bot/__init__.py").write_text(
        "raise AssertionError('working directory imported')\n"
    )
    if defect == "metadata-only":
        modules.clear()
    if defect == "missing-module":
        del modules["discord_stats_bot/release_manifest.py"]
    files = {
        **modules,
        f"{info}/METADATA": "Name: discord-stats-bot\nVersion: 1.2.3\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{info}/entry_points.txt": (
            "[console_scripts]\ndiscord-stats-bot = discord_stats_bot.main:main\n"
            "kanami-web-admin = discord_stats_bot.web.main:main\n"
        ),
    }
    record = f"{info}/RECORD"
    with ZipFile(wheel, "w") as archive:
        for path, contents in files.items():
            archive.writestr(path, contents)
        archive.writestr(record, "".join(f"{path},,\n" for path in [*files, record]))
    venv = tmp_path / "wheel-venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True)
    python = venv / "bin/python"
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            python,
            "--offline",
            "--no-index",
            "--no-deps",
            wheel,
        ],
        cwd=tmp_path,
        check=True,
    )
    if defect == "editable":
        (
            next(venv.glob(f"lib/python*/site-packages/{info}")) / "direct_url.json"
        ).write_text(
            json.dumps({"url": source.as_uri(), "dir_info": {"editable": True}})
        )
    result = subprocess.run(
        [
            python,
            "-I",
            "-c",
            "import runpy, sys; runpy.run_path(sys.argv[1])['check_install'](sys.argv[2])",
            ROOT / "scripts/check_release_wheel.py",
            "1.2.4" if defect == "wrong-version" else "1.2.3",
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert "checkout code imported" not in result.stderr
    assert "working directory imported" not in result.stderr
    if defect:
        assert result.returncode == 1
        assert diagnostic in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert str(venv / "lib") in result.stdout
        assert str(source) not in result.stdout
        assert "discord_stats_bot.release_manifest:" in result.stdout
