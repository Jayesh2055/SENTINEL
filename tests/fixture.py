"""Exercise the real Python HTTP server against sentineltest with a simulated Ollama service."""

import asyncio
import json
import os
import re
import warnings

import aiomysql
import httpx

from backend import ollama
from backend.config import ROOT, check
from database import storage as db

SENTENCE = "The committee approved a budget of 350 euros for the research contract renewal."


def model(req):
    assert req.url.host == "127.0.0.1" and req.url.port == 11434

    def reply(data):
        return httpx.Response(200, json=data)

    if req.url.path == "/api/tags":
        return reply(
            {
                "models": [
                    {"name": n} for n in ("gemma4:12b", "local-coder:4b", "nomic-embed-text:latest")
                ]
            }
        )
    payload = json.loads(req.content)
    if req.url.path == "/api/show":
        caps = {
            "gemma4:12b": ["completion", "vision", "thinking"],
            "local-coder:4b": ["completion"],
        }
        return reply({"capabilities": caps.get(payload["model"], ["embedding"])})
    if req.url.path == "/api/embed":
        return reply({"embeddings": [[1] + [0] * 767 for _ in payload["input"]]})
    assert req.url.path == "/api/chat"
    if payload["stream"]:
        return httpx.Response(
            200,
            text='{"message":{"content":"Sample "}}\n{"message":{"content":"answer."},"done":true}\n',
        )
    content = payload["messages"][-1]["content"]
    data = json.loads(content) if content.startswith("{") else {}
    q = data.get("question", "")
    if "allowed" in data:
        mode = (
            "chat"
            if q.startswith("Translate this")
            else "compose"
            if q.startswith("Draft")
            else "explain"
        )
        result = {"mode": mode, "requiresFiles": mode != "chat"}
    elif "proposals" in data:
        result = {"supported": [1]}
    elif "passages" in data:
        supported = SENTENCE in data["passages"][0]["text"] and "budget" in q.lower()
        result = {
            "items": [{"id": 1, "quote": SENTENCE, "claim": "The renewal budget is 350 euros."}]
            if supported
            else []
        }
    else:
        result = {"description": "Test visual"}
    return reply({"message": {"content": json.dumps(result)}})


async def prepare():
    check(
        db.settings()["db"].lower() != "sentineltest",
        "Reserve sentineltest for tests. Choose another application database.",
    )
    os.environ["SENTINEL_MYSQL_DATABASE"] = "sentineltest"
    conn = await aiomysql.connect(**db.settings())
    try:
        async with conn.cursor() as cur:
            schema = (ROOT / "database/sentinel.sql").read_text(encoding="utf-8")
            tables = re.findall(r"^CREATE TABLE [^;]+;", schema, re.MULTILINE)
            assert len(tables) == 7
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Table .* already exists")
                for sql in tables:
                    await cur.execute(sql)
            for table in ("chats", "users"):
                await cur.execute(f"SELECT 1 FROM {table} LIMIT 1")
                check(not await cur.fetchone(), "Start with an empty sentineltest database.")
    finally:
        conn.close()


async def cleanup(*emails):
    os.environ["SENTINEL_MYSQL_DATABASE"] = "sentineltest"
    await db.open_db()
    try:
        for email in emails:
            user = await db.one("SELECT id FROM users WHERE email=%s", email)
            if user:
                await db.run(
                    "DELETE c FROM chats c JOIN chat_owners o ON c.id=o.chat_id WHERE o.user_id=%s",
                    user["id"],
                )
                await db.run("DELETE FROM users WHERE id=%s", user["id"])
    finally:
        await db.close_db()


if __name__ == "__main__":
    from backend.cli import serve

    asyncio.run(prepare())
    ollama._transport = httpx.MockTransport(model)
    serve()
