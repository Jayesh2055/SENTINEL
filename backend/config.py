import os
import time
from io import StringIO
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
READER_DIR = ROOT / "backend" / "reader"
env = ROOT / ".env"
if env.exists():
    lines = env.read_text(encoding="utf-8-sig").splitlines()
    load_dotenv(
        stream=StringIO(
            "\n".join(s for s in lines if s.lstrip().startswith("SENTINEL_") and "=" in s)
        ),
        interpolate=False,
    )
for key in (
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
):
    os.environ[key] = "false"

MODEL = os.getenv("SENTINEL_MODEL") or "gemma4:12b"
EMB = os.getenv("SENTINEL_EMBED_MODEL") or "nomic-embed-text"
IMAGE = "sentinel-reader:1"
PORT = int(os.getenv("SENTINEL_PORT") or 4317)
if not 1024 <= PORT <= 65535:
    raise ValueError("Invalid local port.")
ORIGIN = f"http://127.0.0.1:{PORT}"
LIMIT = 64 * 1024 * 1024
FORMATS = [
    "pdf",
    "ppt",
    "pptx",
    "doc",
    "docx",
    "odt",
    "odp",
    "rtf",
    "txt",
    "md",
    "csv",
    "json",
    "webp",
    "jpg",
    "jpeg",
    "png",
]
PICTURES = ("jpg", "jpeg", "webp", "png")


class LocalError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def check(condition, message, code=400):
    if not condition:
        raise LocalError(message, code)


def bounded(value, limit):
    return (
        isinstance(value, str)
        and value.strip()
        and len(value.encode("utf-16-le", "surrogatepass")) <= 2 * limit
    )


def error_text(exc):
    return (
        str(exc)
        if isinstance(exc, LocalError)
        else "The operation failed. Check local services, free memory and disk space."
    )


def now():
    return time.time_ns() // 1_000_000
