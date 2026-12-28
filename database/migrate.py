"""Optional read-only SQLite import into an empty MySQL history."""

import json
import os
import sqlite3
import warnings
from contextlib import closing
from pathlib import Path

from backend.config import LocalError, check

from . import storage as db

COLUMNS = {
    "chats": "id,title,updated,pin",
    "messages": "id,chat,body",
    "files": "id,chat,name,photo,meta",
    "chunks": "file,loc,body,vec",
}


async def counts(execute=db.run):
    return {
        table: (await execute(f"SELECT COUNT(*) AS n FROM {table}"))[0]["n"] for table in COLUMNS
    }


async def migrate(source, owner_email=None):
    path = Path(source).resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as old:
        old.execute("BEGIN")
        check(not old.execute("PRAGMA foreign_key_check").fetchone(), "Invalid SQLite references.")
        async with db.transaction() as execute:
            for table in COLUMNS:
                check(
                    not await execute(f"SELECT 1 FROM {table} LIMIT 1 FOR UPDATE"),
                    "Import stopped. All four MySQL tables must be empty.",
                )
            owner = None
            if await execute("SELECT id FROM users LIMIT 1 FOR UPDATE") or owner_email:
                check(
                    owner_email,
                    "Set SENTINEL_IMPORT_EMAIL to the destination account before importing.",
                )
                owners = await execute(
                    "SELECT id FROM users WHERE email=%s FOR UPDATE", owner_email
                )
                check(owners, "The destination account does not exist.")
                owner = owners[0]["id"]
            copied = {}
            for table, columns in COLUMNS.items():
                copied[table] = 0
                params = ",".join(["%s"] * len(columns.split(",")))
                for row in old.execute(f"SELECT {columns} FROM {table} ORDER BY rowid"):
                    if table == "messages":
                        message = json.loads(row[2])
                        check(
                            isinstance(message, dict) and message.get("role"),
                            "Invalid SQLite message.",
                        )
                    with warnings.catch_warnings():
                        warnings.simplefilter("error")
                        await execute(f"INSERT INTO {table} ({columns}) VALUES ({params})", *row)
                    copied[table] += 1
            if owner:
                await execute(
                    "INSERT INTO chat_owners(chat_id,user_id) SELECT id,%s FROM chats", owner
                )
            actual = await counts(execute)
            check(actual == copied, "Row count mismatch. Import rolled back.")
            return actual


async def database_command(source):
    name = await db.open_db()
    try:
        print("Connected to local MySQL database", name)
        if source is not None:
            folder = Path(os.getenv("SENTINEL_DIR") or Path.home() / ".sentinel-local")
            result = await migrate(
                source or folder / "history.sqlite", os.getenv("SENTINEL_IMPORT_EMAIL")
            )
            print("Import committed. Original SQLite history retained.")
        else:
            result = await counts()
            print("Login tables ready (users, sessions, chat_owners).")
        print(result)
    except LocalError:
        raise
    except Exception as exc:
        raise LocalError(
            "Database operation failed. Check the SQLite path, MySQL configuration and README.md."
        ) from exc
    finally:
        await db.close_db()
