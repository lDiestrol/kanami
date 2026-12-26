from pathlib import Path

import pytest

from discord_stats_bot import source_offer

REVISION = "a" * 40
ARCHIVE = f"https://example.org/source/{REVISION}.tar.gz"


@pytest.fixture
def revision_file(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(source_offer, "__file__", str(tmp_path / "source_offer.py"))
    return tmp_path / source_offer.SOURCE_REVISION_FILE


def test_source_offer_requires_explicit_deployment_url(revision_file):
    revision_file.write_text(f"{REVISION}\n")
    assert source_offer.source_offer_url(None) is None
    assert source_offer.source_offer_url(ARCHIVE) == ARCHIVE


def test_source_offer_accepts_operator_verified_checkout(revision_file):
    assert source_offer.source_offer_url(ARCHIVE) == ARCHIVE


@pytest.mark.parametrize("stored", ["b" * 40 + "\n", "invalid"])
def test_source_offer_rejects_mismatched_wheel_commit(revision_file, stored):
    revision_file.write_text(stored)
    with pytest.raises(ValueError, match="does not match the wheel source commit"):
        source_offer.source_offer_url(ARCHIVE)


@pytest.mark.parametrize(
    "url",
    [
        ARCHIVE.replace("https://", "http://"),
        ARCHIVE.replace("example.org", "localhost"),
        ARCHIVE.replace("example.org", "user:password@example.org"),
        ARCHIVE.replace(REVISION, "main"),
        ARCHIVE.replace(REVISION, "a" * 12),
        ARCHIVE.replace(REVISION, "0" * 40),
        ARCHIVE.replace("source/", f"source/{'b' * 40}/"),
        ARCHIVE.replace("source/", "source/../"),
        ARCHIVE + "?token=value",
        ARCHIVE + "#fragment",
        ARCHIVE + ")",
    ],
)
def test_source_offer_rejects_unpinned_or_unsafe_urls(url):
    with pytest.raises(ValueError, match="KANAMI_SOURCE_URL"):
        source_offer.source_offer_url(url)
