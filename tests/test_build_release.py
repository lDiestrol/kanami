import errno
import hashlib
import json
import shutil
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from zipfile import ZipFile

import pytest

SPEC = spec_from_file_location(
    "build_release", Path(__file__).resolve().parents[1] / "scripts/build_release.py"
)
builder = module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


def test_project_license_texts_match_gnu_and_historical_mit():
    expected = {
        "LICENSE": "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0",
        "LICENSE-MIT": "bc60b5e20f90de98df15f29823c773369d8919eb605f917ea2cafac398eddeb3",
    }
    for path, digest in expected.items():
        assert (
            hashlib.sha256((builder.SOURCE / path).read_bytes()).hexdigest() == digest
        )


def test_sbom_preserves_known_dependency_declarations_without_concluding_licenses(
    tmp_path,
):
    wheels = []
    for name, license_header in {
        "kanami": "License-Expression: AGPL-3.0-only\n",
        "mit_dependency": "License-Expression: MIT\n",
        "combined_dependency": "License-Expression: MIT AND PSF-2.0\n",
        "legacy_dependency": "License: BSD\n",
        "unrecognized_dependency": "License-Expression: LicenseRef-Unverified\n",
    }.items():
        path = tmp_path / f"{name}-1.0.0-py3-none-any.whl"
        with ZipFile(path, "w") as wheel:
            wheel.writestr(
                f"{name}-1.0.0.dist-info/METADATA",
                f"Metadata-Version: 2.4\nName: {name}\nVersion: 1.0.0\n{license_header}",
            )
        wheels.append(path)
    output = tmp_path / "kanami.spdx.json"
    archive = {"filename": "kanami.tar.gz", "sha256": "a" * 64}
    builder.write_sbom(output, archive, wheels, wheels[0], 0)
    sbom = json.loads(output.read_bytes())
    assert {pkg["name"]: pkg["licenseDeclared"] for pkg in sbom["packages"]} == {
        "Kanami wheelhouse": "NOASSERTION",
        "kanami": "AGPL-3.0-only",
        "mit_dependency": "MIT",
        "combined_dependency": "MIT AND PSF-2.0",
        "legacy_dependency": "NOASSERTION",
        "unrecognized_dependency": "NOASSERTION",
    }
    assert {pkg["licenseConcluded"] for pkg in sbom["packages"]} == {"NOASSERTION"}


@pytest.fixture
def artifacts(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    paths = tuple(
        source / name for name in ("kanami.tar.gz", "sbom.json", "inventory.json")
    )
    for path in paths:
        path.write_text(path.name)
    return paths


def test_publish_complete_output(tmp_path, artifacts):
    output = tmp_path / "output"
    builder.publish_output(output, artifacts)
    assert {p.name: p.read_bytes() for p in output.iterdir()} == {
        p.name: p.read_bytes() for p in artifacts
    }
    assert sorted(p.name for p in tmp_path.iterdir()) == ["output", "source"]


@pytest.mark.parametrize("failure", ["sbom.json", "inventory.json", "rename", "digest"])
def test_publish_failure_keeps_destination_absent_and_allows_retry(
    tmp_path, artifacts, monkeypatch, failure
):
    output = tmp_path / "output"
    original_copy = shutil.copyfile

    def interrupted_copy(source, destination):
        if source.name == failure:
            destination.write_bytes(b"partial")
            raise OSError(errno.ENOSPC, "injected write failure")
        result = original_copy(source, destination)
        if failure == "digest" and source.name == "inventory.json":
            destination.write_bytes(b"x" * source.stat().st_size)
        return result

    def interrupted_rename(source, destination):
        raise OSError(errno.EIO, "injected publication failure")

    with monkeypatch.context() as patch:
        patch.setattr(builder.shutil, "copyfile", interrupted_copy)
        if failure == "rename":
            patch.setattr(builder, "rename_without_replacement", interrupted_rename)
        with pytest.raises(ValueError if failure == "digest" else OSError):
            builder.publish_output(output, artifacts)

    assert list(tmp_path.iterdir()) == [artifacts[0].parent]
    builder.publish_output(output, artifacts)
    assert len(list(output.iterdir())) == 3


@pytest.mark.parametrize("existing", ["empty", "with_file", "concurrent", "symlink"])
def test_publish_never_replaces_an_existing_destination(
    tmp_path, artifacts, monkeypatch, existing
):
    output = tmp_path / "output"
    original_rename = builder.rename_without_replacement

    def concurrent_creation(source, destination):
        destination.mkdir()
        original_rename(source, destination)

    if existing == "concurrent":
        monkeypatch.setattr(builder, "rename_without_replacement", concurrent_creation)
    elif existing == "symlink":
        output.symlink_to(tmp_path / "missing")
    else:
        output.mkdir()
        if existing == "with_file":
            (output / "keep").write_text("existing bytes")

    with pytest.raises(FileExistsError):
        builder.publish_output(output, artifacts)

    if existing == "with_file":
        assert [(p.name, p.read_text()) for p in output.iterdir()] == [
            ("keep", "existing bytes")
        ]
    elif existing == "symlink":
        assert output.readlink() == tmp_path / "missing"
        assert not output.exists()
    else:
        assert list(output.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["output", "source"]


@pytest.mark.parametrize(
    "missing", ["alembic.ini", "migrations/env.py", "migrations/script.py.mako"]
)
def test_missing_migration_resource(tmp_path, missing):
    versions = tmp_path / "migrations/versions"
    versions.mkdir(parents=True)
    (versions / "sample.py").write_text(
        'revision: str = "revision"\ndown_revision: str | None = None\n'
    )
    for resource in {
        "alembic.ini",
        "migrations/env.py",
        "migrations/script.py.mako",
    } - {missing}:
        (tmp_path / resource).touch()
    with pytest.raises(ValueError, match=f"Missing migration resource: {missing}"):
        builder.migration_head(tmp_path)
