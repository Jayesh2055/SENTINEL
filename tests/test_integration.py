"""FastAPI requests with real test MySQL storage and deterministic model replies."""

import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend import auth, ollama
from backend.config import ORIGIN, ROOT, now
from backend.server import app
from database import storage as db
from tests.fixture import cleanup, model, prepare


class Integration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(os.environ))
        self.enterContext(patch.object(ollama, "_transport", httpx.MockTransport(model)))
        await prepare()
        await db.open_db()
        self.account = {
            "name": "Test User",
            "email": str(uuid4()) + "@example.test",
            "password": "Synthetic passphrase for integration",
        }
        self.other = dict(self.account, email=str(uuid4()) + "@example.test")
        self.legacy = str(uuid4())
        self.api = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url=ORIGIN,
                headers={"origin": ORIGIN, "x-sentinel": "local"},
            )
        )

    async def asyncTearDown(self):
        await db.run("DELETE FROM chats WHERE id=%s", self.legacy)
        await db.close_db()
        await cleanup(self.account["email"], self.other["email"])

    async def post(self, path, data=None, status=200, **headers):
        payload = {"content": data} if isinstance(data, bytes) else {"json": data or {}}
        response = await self.api.post("/" + path, **payload, headers=headers)
        self.assertEqual(response.status_code, status, path)
        return response

    async def call(self, path, data=None, **headers):
        return (await self.post(path, data, **headers)).json()

    async def ask(self, question, files=None, mode="auto", chat=None, preferences=None, **prefs):
        reply = await self.post(
            "ask",
            {
                "chat": chat or self.chat,
                "question": question,
                "files": files or [],
                "mode": mode,
                "preferences": preferences or prefs,
            },
        )
        events = [json.loads(line) for line in reply.text.splitlines()]
        self.assertEqual(events[0]["status"], "Working locally")
        return events[-1]

    async def test_history_and_accounts(self):
        await db.run(
            "INSERT INTO chats(id,title,updated) VALUES(%s,%s,%s)",
            self.legacy,
            "Imported chat",
            now(),
        )
        await self.post("state", status=401)
        await self.post("auth/register", self.account, 403)
        signup = await self.post("auth/register", dict(self.account, setupKey=auth.SETUP_KEY))
        cookie = signup.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("samesite=strict", cookie.lower())
        self.assertNotIn("max-age", cookie.lower())
        code = signup.json()["recoveryCode"]
        state = await self.call("state")
        user_id = state["user"]["id"]
        self.assertEqual(state["list"][0]["id"], self.legacy)
        self.assertEqual([m["name"] for m in state["models"]], ["gemma4:12b", "local-coder:4b"])
        self.assertIn(
            "frame-ancestors 'none'", (await self.api.get("/")).headers["content-security-policy"]
        )
        await self.post("state", status=403, origin="https://example.invalid")
        await self.post("state", status=403, **{"x-sentinel": ""})
        await self.post("auth/register", self.account, 409)
        await self.post("auth/login", dict(self.account, password="incorrect"), 401)
        await self.post("auth/register", dict(self.other, password="short"), 400)
        for status in [401] * 6 + [429]:
            await self.post(
                "auth/reset", dict(self.other, email="missing@example.test", code="wrong"), status
            )
        await self.call("delete", {"chat": self.legacy})
        self.chat = (await self.call("new"))["chat"]
        chat = {"chat": self.chat}
        self.assertIn("unavailable", (await self.ask("Write Python code", code="missing"))["error"])
        self.assertEqual((await self.ask("Hello"))["pair"][1]["text"], "Sample answer.")
        sample = (ROOT / "frontend/examples/committee-notes.txt").read_bytes()
        headers = {"x-chat": self.chat, "x-name": "committee-notes.txt"}
        upload = await self.call("upload", sample, **headers)
        selected = [upload["added"]]
        self.assertIn("Hybrid", upload["files"][0]["meta"])
        result = await self.ask(
            "What is the budget?", selected, "explain", preferences={"files": "local-coder:4b"}
        )
        self.assertEqual(result["pair"][1]["model"], "local-coder:4b")
        self.assertEqual(result["pair"][1]["text"], "The renewal budget is 350 euros. [1]")
        self.assertIn(result["pair"][1]["cites"][0]["quote"], sample.decode())
        typed = await self.ask("Translate this to French: Thanks!", selected)
        self.assertFalse(typed["pair"][0]["files"])
        draft = await self.ask("Draft an email about the budget in this document", selected)
        self.assertTrue(draft["pair"][1]["generated"])
        self.assertIn(
            "Insufficient evidence",
            (await self.ask("Who is the supplier?", selected))["pair"][1]["kind"],
        )
        other_chat = (await self.call("new"))["chat"]
        self.assertIn("belonging", (await self.ask("budget", selected, chat=other_chat))["error"])
        await self.call("rename", dict(chat, title="Budget review 📚"))
        await self.call("pin", chat)
        original = self.api.cookies["sl"]
        self.api.cookies.clear()
        await self.call("auth/register", self.other)
        self.assertFalse((await self.call("state"))["list"])
        for path in ("open", "delete", "pin", "rename", "remove", "ask"):
            await self.post(path, chat, 404)
        await self.post("upload", sample, 404, **headers)
        await self.post("new", status=401, **{"x-sentinel-account": user_id})
        await self.call("lock")
        remembered = await self.post("auth/login", dict(self.account, remember=True))
        self.assertIn("max-age=2592000", remembered.headers["set-cookie"].lower())
        await db.close_db()
        await db.open_db()
        saved = await self.call("open", chat)
        self.assertEqual(saved["list"][0]["title"], "Budget review 📚")
        self.assertEqual(saved["list"][0]["pin"], 1)
        self.assertEqual(len(saved["messages"]), 10)
        self.assertEqual(saved["files"][0]["id"], selected[0])
        self.assertFalse((await self.call("remove", dict(chat, file=selected[0])))["files"])
        await self.call("delete", chat)
        await self.post("open", chat, 404)
        await self.call("lock")
        await self.post("session", status=401)
        await self.post("session", cookie="sl=" + original)
        reset = dict(self.account, code=code, password="A different synthetic password")
        self.assertNotEqual((await self.call("auth/reset", reset))["recoveryCode"], code)
        await self.post("auth/reset", reset, 401)
        await self.post("session", status=401, cookie="sl=" + original)
        await self.post("auth/login", self.account, 401)
        await self.call("auth/login", reset)
        await db.run("UPDATE sessions SET expires_at=UTC_TIMESTAMP() WHERE user_id=%s", user_id)
        await self.post("state", status=401)
