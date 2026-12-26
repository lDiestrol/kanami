"""Validate the operator's public Corresponding Source offer."""

import re
from pathlib import Path
from urllib.parse import urlsplit

SOURCE_REVISION_FILE = "_source_revision.txt"


def source_offer_url(url: str | None) -> str | None:
    if url is None:
        return None
    # Restrict the value to a plain link safe in both HTML and Discord Markdown.
    if len(url) > 400 or not re.fullmatch(
        r"https://(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+"
        r"[A-Za-z]{2,63}/[A-Za-z0-9._~+/-]+",
        url,
    ):
        raise ValueError("KANAMI_SOURCE_URL must be a plain public HTTPS URL")
    path = urlsplit(url).path
    revisions = re.findall(r"/([0-9a-f]{40})(?=\.|/|$)", path)
    if (
        len(revisions) != 1
        or revisions[0] == "0" * 40
        or any(part in (".", "..") for part in path.split("/"))
    ):
        raise ValueError("KANAMI_SOURCE_URL must identify one full source commit")
    try:
        built_revision = Path(__file__).with_name(SOURCE_REVISION_FILE).read_bytes()
    except FileNotFoundError:
        # Source checkouts and generic wheels require operator verification.
        return url
    if built_revision != f"{revisions[0]}\n".encode("ascii"):
        raise ValueError("KANAMI_SOURCE_URL does not match the wheel source commit")
    return url
