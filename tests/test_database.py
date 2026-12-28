import json
import os
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.config import LocalError, now
from database import storage as db
from database.migrate import counts, migrate
from tests.fixture import prepare


class Database(unittest.IsolatedAsyncioTestCase):
    async def test_migration(self):
        with patch.dict(os.environ), tempfile.TemporaryDirectory() as folder:
            await prepare()
            await db.open_db()
            chat = str(uuid4())
            path = Path(folder) / "history.sqlite"
            old = sqlite3.connect(path)
            try:
                old.executescript("""PRAGMA journal_mode = WAL;
                  CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated INTEGER,pin INTEGER);
                  CREATE TABLE messages(id INTEGER PRIMARY KEY,chat TEXT,body TEXT);
                  CREATE TABLE files(id TEXT PRIMARY KEY,chat TEXT,name TEXT,photo TEXT,meta TEXT);
                  CREATE TABLE chunks(file TEXT,loc TEXT,body TEXT,vec BLOB);""")
                vector = (1, -0.25, 0, 0.75)
                photo = "aGVsbG8=" * 10000
                title = "Résumé 📖"
                timestamp = now()
                history = [{"role": "user", "text": "Hello"}, {"role": "assistant", "text": "Hi"}]
                old.execute("INSERT INTO chats VALUES(?,?,?,1)", (chat, title, timestamp))
                old.executemany(
                    "INSERT INTO messages VALUES(?,?,?)",
                    [(7, chat, json.dumps(history[0])), (9, chat, "{}")],
                )
                old.commit()
                with self.assertRaisesRegex(LocalError, "Invalid SQLite message"):
                    await migrate(path)
                self.assertFalse(any((await counts()).values()))
                old.execute("UPDATE messages SET body=? WHERE id=9", (json.dumps(history[1]),))
                old.executemany(
                    "INSERT INTO files VALUES(?,?,?,?,?)",
                    [
                        ("z", chat, "photo.jpg", photo, "Photo"),
                        ("a", chat, "notes.txt", None, "Text"),
                    ],
                )
                old.executemany(
                    "INSERT INTO chunks VALUES(?,?,?,?)",
                    [
                        ("a", "Page 2", "Second", struct.pack("<4f", *vector)),
                        ("a", "Page 1", "First", None),
                    ],
                )
                old.commit()
                self.assertEqual(
                    await migrate(path), {"chats": 1, "messages": 2, "files": 2, "chunks": 2}
                )
                with self.assertRaisesRegex(LocalError, "must be empty"):
                    await migrate(path)
                self.assertEqual(await db.chats(str(uuid4())), [])
                self.assertEqual(
                    await db.one("SELECT * FROM chats WHERE id=%s", chat),
                    {"id": chat, "title": title, "updated": timestamp, "pin": 1},
                )
                self.assertEqual(await db.history(chat), history)
                self.assertEqual([f["id"] for f in await db.files_for(chat)], ["z", "a"])
                self.assertEqual(
                    (await db.one("SELECT photo FROM files WHERE id='z'"))["photo"], photo
                )
                rows = await db.rows_for(chat, ["a"])
                self.assertEqual([r["text"] for r in rows], ["Second", "First"])
                self.assertEqual(rows[0]["vec"], vector)
                self.assertIsNone(rows[1]["vec"])
                self.assertFalse(await db.rows_for(str(uuid4()), ["a"]))
                await db.run("DELETE FROM chats WHERE id=%s", chat)
                self.assertFalse(any((await counts()).values()))
                self.assertEqual(old.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 2)
            finally:
                old.close()
                await db.run("DELETE FROM chats WHERE id=%s", chat)
                await db.close_db()
