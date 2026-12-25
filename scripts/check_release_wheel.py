"""Run package regressions against the verified wheel installed in the test venv."""

import json
import sys
import sysconfig
from importlib import import_module
from importlib.metadata import distribution
from pathlib import Path

PACKAGE = "discord_stats_bot"
PACKAGE_TESTS = (
    "tests/test_versioning.py",
    "tests/test_release_manifest.py",
    "tests/test_release_metadata.py",
    "tests/test_release_verification.py",
)


def check_install(expected_version: str) -> None:
    site = Path(sysconfig.get_path("purelib")).resolve()
    dist = distribution("discord-stats-bot")
    if (
        sys.prefix == sys.base_prefix
        or not site.is_relative_to(Path(sys.prefix).resolve())
        or Path(dist.locate_file("")).resolve() != site
        or dist.version != expected_version
    ):
        raise ValueError(
            "Application distribution is outside the venv or version differs"
        )
    if (
        json.loads(dist.read_text("direct_url.json") or "{}")
        .get("dir_info", {})
        .get("editable")
    ):
        raise ValueError("Application distribution is editable")

    package_dir = site / PACKAGE
    payload = {
        Path(dist.locate_file(file)).resolve()
        for file in dist.files or ()
        if file.parts[0] == PACKAGE
    }
    for module_name in (
        PACKAGE,
        f"{PACKAGE}.versioning",
        f"{PACKAGE}.release_manifest",
        f"{PACKAGE}.release_metadata",
        f"{PACKAGE}.release_verification",
    ):
        import_module(module_name)
    for name in ("discord-stats-bot", "kanami-web-admin"):
        entrypoint = dist.entry_points.select(group="console_scripts", name=name)
        (command,) = entrypoint
        if not command.module.startswith(f"{PACKAGE}.") or not callable(command.load()):
            raise ValueError(f"Invalid application entry point: {name}")

    for name, module in tuple(sys.modules.items()):
        if name != PACKAGE and not name.startswith(f"{PACKAGE}."):
            continue
        if filename := getattr(module, "__file__", None):
            origin = Path(filename).resolve()
            installed = (
                origin.is_relative_to(package_dir)
                and origin in payload
                and origin.is_file()
            )
        else:
            origin = site.joinpath(*name.split("."))
            paths = [Path(path).resolve() for path in getattr(module, "__path__", ())]
            installed = paths == [origin] and any(
                path.is_relative_to(origin) for path in payload
            )
        if not installed:
            raise ValueError(f"Application module is outside the wheel payload: {name}")
        print(f"{name}: {origin}")


def main(expected_version: str) -> int:
    import pytest

    if not sys.flags.isolated:
        raise ValueError("Run wheel regressions with Python -I")
    check_install(expected_version)
    result = pytest.main(
        [
            "-q",
            "--import-mode=importlib",
            "--noconftest",
            "-o",
            "pythonpath=",
            *PACKAGE_TESTS,
        ]
    )
    if result == 0:
        check_install(expected_version)
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
