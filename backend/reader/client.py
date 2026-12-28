"""Bounded input and output for the existing isolated document reader."""

import asyncio
import contextlib
import json
import re
from uuid import uuid4

from ..config import IMAGE, PICTURES, READER_DIR, LocalError, check


async def _convert(buf, ext, deep):
    name = "sentinel-" + str(uuid4())
    command = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--pull=never",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=512m,mode=1777",
        "--memory=1300m",
        "--memory-swap=1300m",
        "--cpus=2",
        "--pids-limit=128",
        IMAGE,
        (READER_DIR / "convert.py").read_text(encoding="utf-8"),
        ext,
    ]
    if deep:
        command.append("visual")
    pipe = asyncio.subprocess.PIPE
    proc = await asyncio.create_subprocess_exec(
        *command, stdin=pipe, stdout=pipe, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        async with asyncio.timeout(600):
            proc.stdin.write(buf)
            proc.stdin.close()
            data = bytearray()
            while part := await proc.stdout.read(65536):
                data.extend(part)
                if len(data) > (42000000 if deep else 9000000):
                    raise ValueError()
            if await proc.wait():
                raise ValueError()
            return json.loads(data)
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(OSError, TimeoutError):
                cleanup = await asyncio.create_subprocess_exec(
                    "docker",
                    "kill",
                    name,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await asyncio.wait_for(cleanup.wait(), 10)
            await proc.stdout.read()
            await proc.wait()


async def parse_file(buf, ext, deep=False):
    if ext in ("md", "txt", "csv", "json"):
        check(len(buf) <= 850000 and b"\0" not in buf, "Use a smaller UTF-8 text file.")
        try:
            lines = re.split(r"\r?\n", buf.decode("utf-8-sig"))
        except UnicodeDecodeError:
            raise LocalError("Save this file as UTF-8.") from None
        return {
            "pages": [
                [f"Lines {i + 1}–{min(i + 60, len(lines))}", "\n".join(lines[i : i + 60])]
                for i in range(0, len(lines), 60)
            ]
        }
    try:
        result = await _convert(buf, ext, deep)
    except (OSError, TimeoutError, ValueError) as exc:
        raise LocalError(
            "File conversion failed or timed out. Start Docker, run npm run quickstart or split the file.",
            422,
        ) from exc
    check(
        not result.get("error"),
        "The converter cannot read this file. Check file type, password and the 100-page limit.",
        422,
    )
    pages = result.get("pages")
    check(isinstance(pages, list) and len(pages) <= 100, "Invalid converter output.")
    if deep:
        previews = result.get("previews")
        check(
            isinstance(previews, list)
            and len(previews) == len(pages)
            and all(
                isinstance(p, str) and len(p) <= 320000 and re.fullmatch("[a-zA-Z0-9+/=]*", p)
                for p in previews
            ),
            "Could not render the visual previews.",
        )
    if result.get("photo"):
        check(
            ext in PICTURES
            and isinstance(result["photo"], str)
            and re.fullmatch("[a-zA-Z0-9+/=]+", result["photo"]),
            "Unexpected image data.",
        )
    return result
