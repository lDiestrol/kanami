"""Validate release workflow inputs and verify the F-04.B engineering output."""

import argparse
import filecmp
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

from build_release import (
    SOURCE,
    export_source,
    migration_head,
    wheel_info,
    write_sbom,
)

from discord_stats_bot.release_manifest import (
    PROFILE,
    describe_file,
    verify_local_asset,
)
from discord_stats_bot.release_metadata import ReleaseMetadata
from discord_stats_bot.versioning import ProductVersion, ReleaseStage

REPOSITORY = "lDiestrol/kanami"
REPOSITORY_ID = "1352779413"
WORKFLOW = ".github/workflows/release-ci.yml"
MODES = ("engineering", "tagged-provenance", "prepare")
PACKAGE = "discord-stats-bot"
SBOM = "kanami.spdx.json"
INVENTORY = "engineering-inventory.json"


class GateError(ValueError):
    """A stable code suitable for logs and automation."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def unique_object(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON member")
    return result


def git_output(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=SOURCE, text=True).strip()


def project_identity(source: Path) -> tuple[str, ProductVersion]:
    project = tomllib.loads((source / "pyproject.toml").read_text())["project"]
    return project["name"], ProductVersion.parse_pep440(project["version"])


def check_source(
    env, inputs: dict, revision: str, package: tuple, tagged_revision: str | None = None
) -> str:
    mode = inputs.get("mode")
    if mode not in MODES:
        raise GateError("unsupported_mode")
    if inputs.get("profile") != PROFILE["id"]:
        raise GateError("unsupported_profile")
    if (
        env.get("GITHUB_SERVER_URL") != "https://github.com"
        or env.get("GITHUB_REPOSITORY") != REPOSITORY
        or env.get("GITHUB_REPOSITORY_ID") != REPOSITORY_ID
    ):
        raise GateError("unexpected_repository")
    if env.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise GateError("unexpected_trigger")
    ref = env.get("GITHUB_REF", "")
    if env.get("GITHUB_WORKFLOW_REF") != f"{REPOSITORY}/{WORKFLOW}@{ref}":
        raise GateError("unexpected_workflow")
    if (
        not re.fullmatch(r"[0-9a-f]{40}", revision)
        or revision == "0" * 40
        or env.get("GITHUB_SHA") != revision
        or env.get("GITHUB_WORKFLOW_SHA") != revision
        or inputs.get("expected_sha") != revision
    ):
        raise GateError("source_sha_mismatch")
    metadata_json = inputs.get("metadata") or ""
    if mode == "engineering":
        if not (ref == "refs/heads/beta" or ref.startswith("refs/heads/feature/")):
            raise GateError("unexpected_source_ref")
        if metadata_json:
            raise GateError("metadata_not_allowed")
        return mode

    owner = REPOSITORY.split("/")[0].casefold()
    if any(
        env.get(name, "").casefold() != owner
        for name in ("GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR")
    ):
        raise GateError("owner_dispatch_required")
    if not ref.startswith("refs/tags/"):
        raise GateError("unexpected_source_ref")
    tag = ref.removeprefix("refs/tags/")
    try:
        version = ProductVersion.parse_semver(tag.removeprefix("v"))
    except ValueError:
        raise GateError("invalid_tag") from None
    if tag != version.tag:
        raise GateError("invalid_tag")
    if version.stage not in (ReleaseStage.STABLE, ReleaseStage.BETA, ReleaseStage.RC):
        raise GateError("unsupported_classification")
    try:
        if not isinstance(metadata_json, str) or len(metadata_json) > 32768:
            raise ValueError("Invalid metadata input")
        metadata = ReleaseMetadata.from_mapping(
            json.loads(metadata_json, object_pairs_hook=unique_object)
        )
    except (ValueError, RecursionError):
        raise GateError("invalid_release_metadata") from None
    if metadata.git_sha != revision:
        raise GateError("metadata_source_sha_mismatch")
    if metadata.version != version or package != (PACKAGE, version):
        raise GateError("release_version_mismatch")
    if tagged_revision != revision:
        raise GateError("tag_source_sha_mismatch")
    if mode == "prepare":
        raise GateError("missing_lifecycle")
    return mode


def check_dispatch() -> None:
    env = os.environ
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    ref = env["GITHUB_REF"]
    revision = git_output("rev-parse", "HEAD")
    tagged = None
    if ref.startswith("refs/tags/"):
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
            cwd=SOURCE,
            capture_output=True,
            check=False,
            text=True,
        )
        if result.returncode == 0:
            tagged = result.stdout.strip()
    mode = check_source(
        env, event["inputs"], revision, project_identity(SOURCE), tagged
    )
    print(json.dumps({"status": "validated", "mode": mode, "commit": revision}))


def regular_file(path: Path) -> None:
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Expected a regular file")


def verify_engineering(
    directory: Path, revision: str, scratch: Path
) -> tuple[list[dict], Path]:
    source = export_source(revision, scratch)
    name, version = project_identity(source)
    if name != PACKAGE:
        raise ValueError("Unexpected application package")
    archive_name = f"kanami-{version}-debian13-amd64.tar.gz"
    if {path.name for path in directory.iterdir()} != {INVENTORY, archive_name, SBOM}:
        raise ValueError("Unexpected engineering output files")
    for path in directory.iterdir():
        regular_file(path)
    inventory = json.loads(
        (directory / INVENTORY).read_bytes(), object_pairs_hook=unique_object
    )
    artifacts = [
        describe_file(directory / filename) for filename in (archive_name, SBOM)
    ]
    wheels = inventory["wheels"]
    expected = {
        "kind": "kanami-engineering-inventory",
        "inventory_version": 1,
        "commit": revision,
        "version": str(version),
        "profile": PROFILE,
        "source_alembic_heads": None,
        "target_alembic_head": migration_head(source),
        "artifacts": artifacts,
        "wheels": wheels,
        "missing_release_evidence": ["lifecycle", "provenance", "authorization"],
    }
    if inventory != expected or not isinstance(wheels, list) or not wheels:
        raise ValueError("Invalid engineering inventory")

    wheel_names = {wheel["filename"] for wheel in wheels}
    if len(wheel_names) != len(wheels) or any(
        not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*\.whl", filename)
        or ".." in filename
        for filename in wheel_names
    ):
        raise ValueError("Invalid or duplicate wheel filename")
    resources = {"alembic.ini", "LICENSE"} | {
        file.relative_to(source).as_posix()
        for file in (source / "migrations").rglob("*")
        if file.is_file()
    }
    layout = scratch / "layout"
    with tarfile.open(directory / archive_name, "r:gz") as archive:
        members = archive.getmembers()
        names = (
            resources
            | {"requirements.lock"}
            | {f"wheelhouse/{filename}" for filename in wheel_names}
        )
        if (
            len(members) != len(names)
            or {m.name for m in members} != names
            or any(not m.isfile() for m in members)
        ):
            raise ValueError("Unexpected application archive members")
        archive.extractall(layout, members=members, filter="data")
    for resource in sorted(resources):
        if not filecmp.cmp(source / resource, layout / resource, shallow=False):
            raise ValueError("Application archive resource differs from Git snapshot")
    wheelhouse = layout / "wheelhouse"
    for wheel in wheels:
        if describe_file(wheelhouse / wheel["filename"]) != wheel:
            raise ValueError("Wheel size or digest differs from inventory")
    wheel_paths = sorted(wheelhouse.iterdir())
    (app,) = (wheel for wheel in wheel_paths if wheel_info(wheel)[0] == PACKAGE)
    if wheel_info(app) != (PACKAGE, version.to_pep440()):
        raise ValueError("Application wheel version differs from Git snapshot")

    epoch = int(git_output("show", "-s", "--format=%ct", revision))
    expected_sbom = scratch / SBOM
    write_sbom(expected_sbom, artifacts[0], wheel_paths, app, epoch)
    if not filecmp.cmp(directory / SBOM, expected_sbom, shallow=False):
        raise ValueError("SPDX 2.3 output differs from the verified wheel inventory")
    for artifact in inventory["artifacts"]:
        verify_local_asset(directory, artifact)
    verify_offline_install(source, layout, app, scratch)
    return artifacts, app


def verify_offline_install(
    source: Path, layout: Path, app: Path, scratch: Path
) -> None:
    requirements = subprocess.check_output(
        [
            "uv",
            "--no-config",
            "export",
            "--locked",
            "--offline",
            "--no-dev",
            "--no-emit-project",
            "--no-header",
        ],
        cwd=source,
    )
    if requirements != (layout / "requirements.lock").read_bytes():
        raise ValueError("Archive lock requirements differ from Git snapshot")

    venv = scratch / "offline"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = str(venv / "bin/python")
    pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    environment = {**os.environ, "PIP_CONFIG_FILE": os.devnull}
    environment.pop("PYTHONPATH", None)
    for args in (
        [
            "install",
            "--no-index",
            "--only-binary=:all:",
            "--require-hashes",
            "--find-links",
            "wheelhouse",
            "-r",
            "requirements.lock",
        ],
        ["install", "--no-index", "--no-deps", str(app)],
        ["check"],
    ):
        subprocess.run(pip + args, cwd=layout, env=environment, check=True)
    subprocess.run(
        [python, "-I", "-m", "alembic", "heads"],
        cwd=layout,
        env=environment,
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-engineering", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--copy-app-wheel", type=Path)
    args = parser.parse_args()
    try:
        if args.verify_engineering is None:
            check_dispatch()
        else:
            revision = args.revision or ""
            if not re.fullmatch(r"[0-9a-f]{40}", revision):
                raise GateError("source_sha_mismatch")
            with tempfile.TemporaryDirectory(prefix="kanami-release-check-") as temp:
                artifacts, app = verify_engineering(
                    args.verify_engineering, revision, Path(temp)
                )
                app_sha256 = describe_file(app)["sha256"]
                _, app_version = wheel_info(app)
                if args.copy_app_wheel:
                    args.copy_app_wheel.mkdir()
                    shutil.copyfile(app, args.copy_app_wheel / app.name)
            checksums = "\n".join(
                f"{item['sha256']}  {item['filename']}" for item in artifacts
            )
            if output := os.environ.get("GITHUB_OUTPUT"):
                with Path(output).open("a", encoding="utf-8") as stream:
                    stream.write(
                        f"checksums<<KANAMI_DIGESTS\n{checksums}\nKANAMI_DIGESTS\n"
                        f"app_wheel_sha256={app_sha256}\napp_wheel_version={app_version}\n"
                    )
            print(checksums)
    except GateError as error:
        print(json.dumps({"status": "blocked", "code": error.code}), file=sys.stderr)
        return 2
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ):
        code = (
            "invalid_engineering_output"
            if args.verify_engineering
            else "invalid_source"
        )
        print(json.dumps({"status": "blocked", "code": code}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
