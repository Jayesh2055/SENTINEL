"""Command line entry point for Sentinel."""

import argparse
import asyncio
import os
import re
import sys

from backend.config import EMB, MODEL, ORIGIN, PORT, LocalError, check, error_text


def serve():
    import uvicorn

    from backend.auth import SETUP_KEY
    from backend.server import app

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started:
                print(
                    "Open Sentinel on this computer. Keep the setup link private.\n"
                    + ORIGIN
                    + "/#"
                    + SETUP_KEY,
                    flush=True,
                )

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=PORT,
        access_log=False,
        log_level="warning",
        server_header=False,
        proxy_headers=False,
        ws="none",
        h11_max_incomplete_event_size=16384,
    )
    server = LocalServer(config)
    asyncio.run(server.serve())
    if not server.started:
        raise SystemExit(1)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Run Sentinel on this computer")
    parser.add_argument(
        "--quickstart", action="store_true", help="Prepare services and start the local server"
    )
    parser.add_argument("--prepare", action="store_true", help="Prepare services and exit")
    parser.add_argument("--text-only", action="store_true", help="Skip the document reader build")
    parser.add_argument(
        "--setup", action="store_true", help="Build the reader, pull models and run checks"
    )
    parser.add_argument(
        "--check", action="store_true", help="Exercise local services with synthetic inputs"
    )
    parser.add_argument("--db-check", action="store_true", help="Check MySQL schema and row counts")
    parser.add_argument(
        "--migrate",
        nargs="?",
        const="",
        metavar="SQLITE",
        help="Copy legacy history to empty MySQL tables",
    )
    parser.add_argument("--test", action="store_true", help="Run the offline tests")
    args = parser.parse_args()
    check(
        re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._:/-]*", MODEL)
        and "cloud" not in MODEL.lower()
        and EMB in ("nomic-embed-text", "minilm:local"),
        "Choose a local Ollama model.",
    )
    if args.test:
        import unittest

        suite = unittest.defaultTestLoader.loadTestsFromName("tests.test_core")
        raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if args.db_check or args.migrate is not None:
        from database.migrate import database_command

        return asyncio.run(database_command(args.migrate))
    if args.quickstart or args.prepare or args.setup or args.check:
        from backend.services import install, prepare, readiness

        if args.quickstart or args.prepare:
            prepare(args.text_only)
        if args.prepare:
            print("Services prepared. Run python sentinel.py.")
            return
        if args.setup:
            install()
        if args.check or args.setup:
            return asyncio.run(readiness())
    serve()


def run():
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (LocalError, OSError, ValueError) as exc:
        print(error_text(exc), file=sys.stderr)
        sys.exit(1)
