"""Setup and health checks, including the optional Docker services."""

import base64
import os
import re
import secrets
import subprocess
from uuid import uuid4

from dotenv import load_dotenv

from database import storage as db

from .config import EMB, IMAGE, MODEL, READER_DIR, ROOT, LocalError, check, now
from .ingest import ingest
from .ollama import catalog, generator_for, pick_model
from .reader import parse_file
from .retrieval import grounded


def docker(*args):
    try:
        return subprocess.run(
            ["docker", *args],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            text=True,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(args, 1, stdout="")


def local_docker():
    host = (
        os.getenv("DOCKER_HOST")
        or docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").stdout.strip()
    )
    check(
        re.match(r"^(unix|npipe)://", host, re.IGNORECASE)
        and docker("info", "--format", "{{.OSType}}").stdout.strip() == "linux",
        "Start a local Docker engine using Linux containers, then retry. See README.md.",
    )


def build_reader(pull=False):
    local_docker()
    args = ["docker", "build"] + (["--pull"] if pull else []) + ["-t", IMAGE, "-"]
    check(
        subprocess.run(
            args, input=(READER_DIR / "Dockerfile").read_bytes(), cwd=ROOT, check=False
        ).returncode
        == 0,
        "The document reader build failed. Retry or run python sentinel.py --quickstart --text-only.",
    )


def prepare(text_only=False):
    path = ROOT / ".env"
    if not path.exists() and not os.getenv("SENTINEL_MYSQL_PASSWORD"):
        local_docker()
        check(docker("compose", "version").returncode == 0, "Install Docker Compose v2 or later.")
        with path.open("x", encoding="utf-8") as file:
            file.write(
                "# Private settings for this installation. Keep this file with your database backups.\n"
                f"SENTINEL_DOCKER_PROJECT=sentinel-{secrets.token_hex(6)}\n"
                "SENTINEL_MYSQL_PORT=3307\nSENTINEL_MYSQL_DATABASE=sentinel\nSENTINEL_MYSQL_USER=sentinel_app\n"
                f"SENTINEL_MYSQL_PASSWORD={secrets.token_hex(32)}\nSENTINEL_CONTAINER_ROOT={secrets.token_hex(32)}\n"
            )
        load_dotenv(path, interpolate=False)
        print("Created private database settings in .env. Keep this file out of Git.")
    if os.getenv("SENTINEL_DOCKER_PROJECT"):
        local_docker()
        args = ["docker", "compose", "-f", "compose.yaml", "up", "-d", "--wait", "db"]
        check(
            subprocess.run(args, cwd=ROOT, check=False).returncode == 0,
            "MySQL could not start. Check Docker, disk space and the port in .env, then retry. Keep the .env file.",
        )
    else:
        print(
            "Using the existing MySQL configuration. No database or accounts will be provisioned."
        )
    if not text_only and docker("image", "inspect", IMAGE).returncode:
        build_reader()


def install():
    build_reader(pull=True)
    for tag in (EMB, MODEL):
        try:
            subprocess.run(["ollama", "pull", tag], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise LocalError("Setup failed. Start Docker and Ollama, then retry --setup.") from exc


async def readiness():
    library = await catalog()
    chat = pick_model(library, "chat")
    ready = docker("image", "inspect", IMAGE).returncode == 0
    print(
        "Reader image",
        ready,
        " Chat",
        chat["name"],
        " Embeddings",
        library["embedReady"],
        flush=True,
    )
    if not library["embedReady"]:
        print("Search uses keywords. To add embeddings, run ollama pull " + EMB)
    key, other = str(uuid4()), str(uuid4())
    await db.open_db()
    try:
        await db.run(
            "INSERT INTO chats(id,title,updated) VALUES(%s,%s,%s),(%s,%s,%s)",
            key,
            "Test",
            now(),
            other,
            "Other",
            now(),
        )
        try:
            example = await ingest(
                key, "sample.txt", b"The committee allocated 350 euros to renew the contract.", None
            )
            file = example["added"]
            docs = await db.rows_for(key, [file])
            if library["embedReady"]:
                check(
                    len(docs[0]["vec"] or []) == (384 if EMB == "minilm:local" else 768),
                    "Embedding check failed.",
                )
            check(not await db.rows_for(other, [file]), "File isolation check failed.")
            match = await grounded(
                "How much was allocated to renew the contract?",
                {},
                docs,
                "extract",
                lambda _: None,
                generator_for(chat),
            )
            check(
                any("350" in c["quote"] for c in match["cites"]),
                "The local model did not return the expected evidence for the sample file. Review model quality before using file answers.",
            )
            await db.run("DELETE FROM chats WHERE id=%s", key)
            check(
                not await db.one("SELECT 1 FROM chunks WHERE file=%s", file),
                "Deletion check failed.",
            )
        finally:
            await db.run("DELETE FROM chats WHERE id IN (%s,%s)", key, other)
    finally:
        await db.close_db()
    print("MySQL, file scoping, retrieval, citations and deletion passed.", flush=True)
    if not ready:
        print("Document reader unavailable. Use python sentinel.py --quickstart for binary files.")
        return
    sample = await parse_file(
        rb"{\rtf1\ansi\fs28 The committee approved a budget of 350 euros for the research contract.}",
        "rtf",
    )
    check(any("350" in p[1] for p in sample["pages"]), "Office conversion failed.")
    image = await parse_file(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        ),
        "png",
    )
    check(image.get("photo"), "Image conversion failed.")
    if not any(m["vision"] for m in library["choices"]):
        print("Reader ready. Install a vision model to enable visual analysis.")
        return
    vision = generator_for(pick_model(library, "vision"))
    await vision(
        [
            {
                "role": "user",
                "content": "Is this a mostly uniform picture? Answer in a few words.",
                "images": [image["photo"]],
            }
        ],
        lambda _: None,
    )
    print(
        "Office-to-PDF extraction and local photo inference completed. Start with python sentinel.py"
    )
