"""Exercise the real Docker worker, optionally with additional sample files."""

import asyncio
import base64
import sys
from pathlib import Path

from backend.config import LocalError
from backend.reader import parse_file


async def main():
    sample = rb"{\rtf1\ansi\fs28 The committee approved a budget of 350 euros for the research contract renewal.}"
    result = await parse_file(sample, "rtf")
    assert any("350" in p[1] for p in result["pages"])
    photo = await parse_file(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        ),
        "png",
    )
    assert photo["photo"] and "OCR" in photo["pages"][0][0]
    try:
        await parse_file(b"not a PDF", "pdf")
    except LocalError as exc:
        assert "cannot read" in str(exc)
    else:
        raise AssertionError("Malformed document accepted")
    for file in map(Path, sys.argv[1:]):
        result = await parse_file(file.read_bytes(), file.suffix[1:].lower())
        assert any("350" in p[1] for p in result["pages"])
    print("Office conversion, OCR and malformed document checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
