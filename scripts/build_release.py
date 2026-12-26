"""Build an engineering payload from a committed Kanami tree."""

import argparse
import ast
import base64
import csv
import ctypes
import gzip
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from datetime import UTC, datetime
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

from discord_stats_bot.release_manifest import (
    PROFILE,
    describe_file,
    verify_local_asset,
)
from discord_stats_bot.source_offer import SOURCE_REVISION_FILE
from discord_stats_bot.versioning import ProductVersion

SOURCE = Path(__file__).resolve().parents[1]
APP_LICENSE = "AGPL-3.0-only"
APP_COPYRIGHT = "Copyright (c) 2026 lDiestrol"
APP_LICENSE_FILES = ("LICENSE", "LICENSE-MIT", "NOTICE")
# SPDX expressions observed in PEP 639 metadata of the reviewed runtime wheels.
DEPENDENCY_LICENSE_DECLARATIONS = frozenset(
    {"Apache-2.0", "BSD-3-Clause", "MIT", "MIT AND PSF-2.0", "PSF-2.0"}
)
RELEASE_LICENSE_FILES = (
    *APP_LICENSE_FILES,
    "third-party-licenses/audioop-lts-0.2.2-sun-notice.txt",
    "third-party-licenses/discord-py-2.7.1-opus-copying.txt",
    "third-party-licenses/mako-1.4.1-authors.txt",
    "third-party-licenses/multidict-6.7.1-apache-2.0.txt",
    "third-party-licenses/sqlalchemy-2.0.51-authors.txt",
)
WHEEL_SOURCE_REVISION = f"discord_stats_bot/{SOURCE_REVISION_FILE}"
INPUTS = (
    "pyproject.toml",
    "uv.lock",
    "README.md",
    *RELEASE_LICENSE_FILES,
    "alembic.ini",
    "migrations",
    "src/discord_stats_bot",
)


def run(*args: str, cwd: Path = SOURCE, **kwargs):
    return subprocess.run(args, cwd=cwd, check=True, **kwargs)


def export_source(revision: str, staging: Path) -> Path:
    archive = staging / "source.tar"
    with archive.open("wb") as output:
        run("git", "archive", revision, "--", *INPUTS, stdout=output)
    source = staging / "source"
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            name = Path(member.name)
            if not (member.isfile() or member.isdir()):
                raise ValueError("Release inputs must be regular files or directories")
            if member.isfile() and name.as_posix() not in INPUTS:
                if name.suffix not in (".py", ".mako") and name.name != ".gitkeep":
                    raise ValueError(f"Unexpected app or migration input: {name}")
        tar.extractall(source, filter="data")
    return source


def migration_head(source: Path) -> str:
    for resource in ("alembic.ini", "migrations/env.py", "migrations/script.py.mako"):
        if not (source / resource).is_file():
            raise ValueError(f"Missing migration resource: {resource}")
    revisions = {}
    for path in sorted((source / "migrations/versions").glob("*.py")):
        values = {}
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in ("revision", "down_revision"):
                    values[node.target.id] = ast.literal_eval(node.value)
        revision, previous = values["revision"], values["down_revision"]
        if revision in revisions:
            raise ValueError("Repeated Alembic revision")
        revisions[revision] = previous
    parents = {value for value in revisions.values() if value is not None}
    heads = revisions.keys() - parents
    if not parents <= revisions.keys() or len(heads) != 1:
        raise ValueError("Expected a complete migration tree with one Alembic head")
    return next(iter(heads))


def wheel_metadata_path(wheel: ZipFile) -> str:
    names = [name for name in wheel.namelist() if name.endswith(".dist-info/METADATA")]
    if len(names) != 1:
        raise ValueError("Expected one wheel METADATA file")
    return names[0]


def wheel_metadata(path: Path):
    with ZipFile(path) as wheel:
        metadata = BytesParser().parsebytes(wheel.read(wheel_metadata_path(wheel)))
    if not metadata["Name"] or not metadata["Version"]:
        raise ValueError("Missing wheel name or version")
    return metadata


def wheel_info(path: Path) -> tuple[str, str]:
    metadata = wheel_metadata(path)
    return metadata["Name"], metadata["Version"]


def verify_app_wheel(path: Path, source: Path, revision: str) -> None:
    with ZipFile(path) as wheel:
        names = wheel.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate application wheel member")
        metadata_path = wheel_metadata_path(wheel)
        info = metadata_path.removesuffix("/METADATA")
        metadata_bytes = wheel.read(metadata_path)
        metadata = BytesParser().parsebytes(metadata_bytes)
        if (
            metadata.get_all("Metadata-Version") not in (["2.4"], ["2.5"])
            or metadata.get_all("License-Expression") != [APP_LICENSE]
            or metadata.get_all("License")
            or sorted(metadata.get_all("License-File", [])) != sorted(APP_LICENSE_FILES)
            or metadata.get_all("Author") != ["lDiestrol"]
        ):
            raise ValueError(
                "Invalid application wheel license metadata or attribution"
            )
        expected = {
            f"{info}/licenses/{filename}": (source / filename).read_bytes()
            for filename in APP_LICENSE_FILES
        }
        license_root = f"{info}/licenses/"
        if {
            name
            for name in names
            if name.startswith(license_root) and name != license_root
        } != set(expected):
            raise ValueError("Invalid application wheel license files")
        expected[metadata_path] = metadata_bytes
        expected[WHEEL_SOURCE_REVISION] = f"{revision}\n".encode("ascii")
        records = list(csv.reader(wheel.read(f"{info}/RECORD").decode().splitlines()))
        for filename, contents in expected.items():
            if filename not in names or wheel.read(filename) != contents:
                raise ValueError(f"Invalid application wheel contents: {filename}")
            digest = base64.urlsafe_b64encode(hashlib.sha256(contents).digest())
            row = [
                filename,
                f"sha256={digest.decode().rstrip('=')}",
                str(len(contents)),
            ]
            if [entry for entry in records if entry and entry[0] == filename] != [row]:
                raise ValueError(f"Invalid application wheel RECORD: {filename}")


def write_json(path: Path, value: dict) -> None:
    path.write_text(
        json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_sbom(
    output: Path, archive: dict, wheels: list[Path], app: Path, epoch: int
) -> None:
    def package(
        identifier,
        name,
        version,
        filename,
        digest,
        *,
        license_id="NOASSERTION",
        copyright_text="NOASSERTION",
    ):
        return {
            "SPDXID": identifier,
            "name": name,
            "versionInfo": version,
            "packageFileName": filename,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": license_id,
            "copyrightText": copyright_text,
            "checksums": [{"algorithm": "SHA256", "checksumValue": digest}],
        }

    packages = [
        package(
            "SPDXRef-Payload",
            "Kanami wheelhouse",
            wheel_info(app)[1],
            archive["filename"],
            archive["sha256"],
        )
    ]
    relationships = [
        {
            "spdxElementId": "SPDXRef-DOCUMENT",
            "relationshipType": "DESCRIBES",
            "relatedSpdxElement": "SPDXRef-Payload",
        }
    ]
    for number, path in enumerate(wheels):
        metadata = wheel_metadata(path)
        declarations = metadata.get_all("License-Expression", [])
        license_id = "NOASSERTION"
        if (
            len(declarations) == 1
            and declarations[0] in DEPENDENCY_LICENSE_DECLARATIONS
        ):
            license_id = declarations[0]
        identifier = f"SPDXRef-Wheel-{number}"
        packages.append(
            package(
                identifier,
                metadata["Name"],
                metadata["Version"],
                path.name,
                describe_file(path)["sha256"],
                license_id=APP_LICENSE if path == app else license_id,
                copyright_text=APP_COPYRIGHT if path == app else "NOASSERTION",
            )
        )
        relationships.append(
            {
                "spdxElementId": "SPDXRef-Payload",
                "relationshipType": "CONTAINS",
                "relatedSpdxElement": identifier,
            }
        )
    write_json(
        output,
        {
            "spdxVersion": "SPDX-2.3",
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": "Kanami application release payload",
            "documentNamespace": f"https://spdx.org/spdxdocs/kanami-{archive['sha256']}",
            "creationInfo": {
                "created": datetime.fromtimestamp(epoch, UTC).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "creators": ["Tool: Kanami engineering release builder"],
            },
            "packages": packages,
            "relationships": relationships,
        },
    )


def pack(layout: Path, path: Path, epoch: int) -> None:
    with (
        path.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as tar,
    ):
        for entry in sorted(layout.rglob("*")):
            if entry.is_file():
                info = tarfile.TarInfo(entry.relative_to(layout).as_posix())
                info.size = entry.stat().st_size
                info.mode = 0o644
                info.mtime = epoch
                with entry.open("rb") as stream:
                    tar.addfile(info, stream)


def rename_without_replacement(source: Path, destination: Path) -> None:
    # Debian/Linux renameat2 with AT_FDCWD and RENAME_NOREPLACE.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    rename.restype = ctypes.c_int
    at_fdcwd, rename_noreplace = -100, 1
    if rename(
        at_fdcwd,
        os.fsencode(source),
        at_fdcwd,
        os.fsencode(destination),
        rename_noreplace,
    ):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def publish_output(output: Path, artifacts: tuple[Path, ...]) -> None:
    staging = Path(tempfile.mkdtemp(prefix=".kanami-release-", dir=output.parent))
    try:
        for artifact in artifacts:
            shutil.copyfile(artifact, staging / artifact.name)
            verify_local_asset(staging, describe_file(artifact))
        rename_without_replacement(staging, output)
    except BaseException:
        shutil.rmtree(staging)
        raise


def build(revision: str, output: Path, find_links: Path | None) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Specify a full Git commit SHA")
    if (
        run(
            "git", "rev-parse", f"{revision}^{{commit}}", capture_output=True, text=True
        ).stdout.strip()
        != revision
    ):
        raise ValueError("Source must identify a commit")
    os_info = platform.freedesktop_os_release()
    if (
        sys.platform,
        platform.machine(),
        sys.implementation.name,
        sys.version_info[:2],
        os_info.get("ID"),
        os_info.get("VERSION_ID"),
    ) != ("linux", "x86_64", "cpython", (3, 13), "debian", "13"):
        raise ValueError("Build on Debian 13 amd64 with CPython 3.13")
    if output.resolve().is_relative_to(SOURCE) or os.path.lexists(output):
        raise ValueError("Choose a new output directory outside the checkout")
    epoch = int(
        run(
            "git",
            "show",
            "-s",
            "--format=%ct",
            revision,
            capture_output=True,
            text=True,
        ).stdout
    )
    with tempfile.TemporaryDirectory(prefix="kanami-release-") as temporary:
        staging = Path(temporary)
        source = export_source(revision, staging)
        (source / "src" / WHEEL_SOURCE_REVISION).write_text(
            f"{revision}\n", encoding="ascii"
        )
        layout = staging / "layout"
        wheelhouse = layout / "wheelhouse"
        wheelhouse.mkdir(parents=True)
        requirements = layout / "requirements.lock"
        with requirements.open("wb") as stream:
            run(
                "uv",
                "--no-config",
                "export",
                "--locked",
                "--offline",
                "--no-dev",
                "--no-emit-project",
                "--no-header",
                cwd=source,
                stdout=stream,
            )
        # pip resolves the exported markers for this interpreter and verifies lock hashes.
        args = ["--no-index", "--find-links", str(find_links)] if find_links else []
        run(
            sys.executable,
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "download",
            "--only-binary=:all:",
            "--require-hashes",
            "--no-deps",
            "-r",
            str(requirements),
            "-d",
            str(wheelhouse),
            *args,
            cwd=source,
        )
        app_output = staging / "app"
        run(
            "uv",
            "--no-config",
            "build",
            "--wheel",
            "--force-pep517",
            "--python",
            sys.executable,
            "--offline",
            "--out-dir",
            str(app_output),
            cwd=source,
            env={**os.environ, "SOURCE_DATE_EPOCH": str(epoch)},
        )
        (app,) = app_output.glob("*.whl")
        name, version = wheel_info(app)
        project = tomllib.loads((source / "pyproject.toml").read_text())["project"]
        if (name, version) != (project["name"], project["version"]):
            raise ValueError("Unexpected application wheel identity")
        verify_app_wheel(app, source, revision)
        product_version = ProductVersion.parse_pep440(version)
        app = Path(shutil.copyfile(app, wheelhouse / app.name))
        shutil.copyfile(source / "alembic.ini", layout / "alembic.ini")
        shutil.copytree(source / "migrations", layout / "migrations")
        for filename in RELEASE_LICENSE_FILES:
            (layout / filename).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / filename, layout / filename)
        head = migration_head(source)
        wheels = sorted(wheelhouse.glob("*.whl"))
        filename = f"kanami-{product_version}-debian13-amd64.tar.gz"
        archive = staging / filename
        pack(layout, archive, epoch)
        description = describe_file(archive)
        sbom = staging / "kanami.spdx.json"
        write_sbom(sbom, description, wheels, app, epoch)
        inventory = staging / "engineering-inventory.json"
        write_json(
            inventory,
            {
                "kind": "kanami-engineering-inventory",
                "inventory_version": 1,
                "commit": revision,
                "version": str(product_version),
                "profile": PROFILE,
                "source_alembic_heads": None,
                "target_alembic_head": head,
                "artifacts": [description, describe_file(sbom)],
                "wheels": [describe_file(wheel) for wheel in wheels],
                "missing_release_evidence": [
                    "lifecycle",
                    "provenance",
                    "authorization",
                ],
            },
        )
        publish_output(output, (archive, sbom, inventory))
    print(f"Engineering payload built from {revision}: {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--find-links", type=Path, help="Use predownloaded wheels only")
    args = parser.parse_args()
    build(
        args.revision,
        args.output.parent.resolve() / args.output.name,
        args.find_links and args.find_links.resolve(),
    )


if __name__ == "__main__":
    main()
