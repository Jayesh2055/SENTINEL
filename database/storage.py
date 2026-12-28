"""MySQL persistence compatible with existing Sentinel installations."""

import asyncio
import json
import os
import struct
from contextlib import asynccontextmanager

import aiomysql

from backend.config import LocalError, check

_pool = None


def settings():
    port = os.getenv("SENTINEL_MYSQL_PORT") or "3306"
    password = os.getenv("SENTINEL_MYSQL_PASSWORD")
    check(port.isdecimal() and 0 < int(port) <= 65535, "Invalid MySQL port.")
    check(password, "Set SENTINEL_MYSQL_PASSWORD in .env. See README.md.")
    return {
        "host": "127.0.0.1",
        "port": int(port),
        "user": os.getenv("SENTINEL_MYSQL_USER") or "sentinel_app",
        "password": password,
        "db": os.getenv("SENTINEL_MYSQL_DATABASE") or "sentinel",
        "charset": "utf8mb4",
        "connect_timeout": 5,
        "autocommit": True,
        "cursorclass": aiomysql.DictCursor,
    }


async def open_db():
    global _pool
    options = settings()
    try:
        _pool = await aiomysql.create_pool(minsize=1, maxsize=4, pool_recycle=300, **options)
        row = await one("""SELECT COUNT(*) AS n FROM information_schema.tables
          WHERE table_schema = DATABASE() AND engine = 'InnoDB'
          AND table_name IN ('chats','messages','files','chunks','users','sessions','chat_owners')""")
        check(
            row["n"] == 7,
            "Run the updated database/sentinel.sql in MySQL Workbench as an administrator to create the login tables.",
        )
        await run("""SELECT c.id,c.title,c.updated,c.pin,m.id,m.chat,m.body,
            f.id,f.chat,f.name,f.photo,f.meta,f.upload_order,p.id,p.file,p.loc,p.body,p.vec
            FROM chats c, messages m, files f, chunks p LIMIT 0""")
        return options["db"]
    except Exception as exc:
        await close_db()
        if isinstance(exc, LocalError):
            raise
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else type(exc).__name__
        raise LocalError(
            f"MySQL connection or schema check failed ({code}). Check the MySQL service, .env and database/sentinel.sql. See README.md."
        ) from None


async def close_db():
    global _pool
    if _pool is not None:
        _pool.close()
        await _pool.wait_closed()
        _pool = None


async def _execute(conn, sql, *args):
    async with conn.cursor() as cur:
        # aiomysql 0.3's bytes adapter is incompatible with newer PyMySQL.
        # Bind binary parameters as hex strings. MySQL decodes them losslessly.
        if any(isinstance(v, bytes) for v in args):
            parts = sql.split("%s")
            if len(parts) != len(args) + 1:
                raise ValueError("SQL parameter count mismatch")
            sql = parts[0] + "".join(
                ("UNHEX(%s)" if isinstance(v, bytes) else "%s") + part
                for part, v in zip(parts[1:], args)
            )
            args = tuple(v.hex() if isinstance(v, bytes) else v for v in args)
        await cur.execute(sql, args or None)
        return list(await cur.fetchall()) if cur.description else cur.rowcount


async def run(sql, *args):
    async with _pool.acquire() as conn:
        return await _execute(conn, sql, *args)


async def one(sql, *args):
    rows = await run(sql, *args)
    return rows[0] if rows else None


@asynccontextmanager
async def transaction():
    async with _pool.acquire() as conn:
        await conn.begin()
        try:
            yield lambda sql, *args: _execute(conn, sql, *args)
            await conn.commit()
        except BaseException:
            if not conn.closed:
                try:
                    await conn.rollback()
                except (aiomysql.Error, OSError, asyncio.CancelledError):
                    conn.close()
            raise


async def chats(user_id):
    return await run(
        """SELECT c.id,c.title,c.updated,c.pin FROM chats c
    JOIN chat_owners o ON o.chat_id=c.id WHERE o.user_id=%s ORDER BY c.pin DESC,c.updated DESC""",
        user_id,
    )


async def history(chat):
    return [
        json.loads(row["body"])
        for row in await run("SELECT body FROM messages WHERE chat=%s ORDER BY id", chat)
    ]


async def files_for(chat):
    return await run(
        "SELECT id,name,photo IS NOT NULL AS visual,meta FROM files WHERE chat=%s ORDER BY upload_order",
        chat,
    )


async def view(chat, user_id):
    files, messages, items = await asyncio.gather(files_for(chat), history(chat), chats(user_id))
    return {"chat": chat, "files": files, "messages": messages, "list": items}


async def rows_for(chat, selection, vectors=True):
    rows = []
    field = "c.vec" if vectors else "NULL AS vec"
    for file in selection:
        passages = await run(
            f"""SELECT c.file,f.name,c.loc,c.body AS text,{field}
          FROM chunks c JOIN files f ON f.id=c.file WHERE f.chat=%s AND f.id=%s ORDER BY c.id""",
            chat,
            file,
        )
        for row in passages:
            blob = row["vec"]
            row["vec"] = struct.unpack(f"<{len(blob) // 4}f", blob) if blob else None
        rows.extend(passages)
    return rows
