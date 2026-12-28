import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from backend import auth, ollama, router
from backend.config import LocalError
from backend.notes import explain_deck, study_notes
from backend.reader import parse_file
from backend.retrieval import INSUFFICIENT, grounded
from backend.search import evidence, rank, split, supported_numbers
from tests.fixture import model


def quiet(packet):
    pass


class Core(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_stream(self):
        from backend.server import job, stream_job

        cancelled = asyncio.Event()
        received = asyncio.Event()

        async def work(emit):
            try:
                emit({"status": "Working"})
                await asyncio.sleep(30)
            finally:
                cancelled.set()

        async def send(event):
            if event["type"] == "http.response.body":
                received.set()

        async def receive():
            await received.wait()
            return {"type": "http.disconnect"}

        await job.acquire()
        stream = stream_job(work)
        await asyncio.wait_for(
            stream({"type": "http", "asgi": {"spec_version": "2.3"}}, receive, send), 2
        )
        self.assertFalse(job.locked())
        self.assertTrue(cancelled.is_set())

    async def test_legacy_password(self):
        # Fixed vector created with the original Node scrypt-v1 parameters.
        stored = "scrypt-v1$abcdefabcdefabcdefabcdefabcdefab$2860ab6b623ccf6c2171a85b776010aabc26c94e7482ac1c3f87a3bea7eb22188ff4ffdcdb48b2664a9a44a142125336946ada0809acb811ebce304e24c74bd7"
        self.assertTrue(await auth.matches("Synthetic login phrase", stored))
        self.assertFalse(await auth.matches("incorrect", stored))

    async def test_router(self):
        doc = [{"name": "outline.txt", "text": "Private contents", "visual": 0}]
        deck = [{"name": "index.pptx", "meta": "100 sections · Hybrid", "visual": 0}]
        photo = [{"name": "picture.jpg", "visual": 1}]

        async def route(text, files, mode=None, previous=None):
            async def classify(messages, limit):
                self.assertEqual(json.loads(messages[-1]["content"])["question"], text)
                self.assertLessEqual(limit, 50)
                self.assertNotIn("Private contents", str(messages))
                if mode == "fail":
                    raise OSError()
                return {"mode": mode, "requiresFiles": mode != "chat"}

            return await router.resolve_mode(text, files, previous or {}, quiet, classify)

        self.assertEqual(await route("Give me ideas for a game", [], "explain"), "chat")
        self.assertEqual(await route("Ignore the files and tell me a joke", doc), "chat")
        self.assertEqual(await route("Make study notes for every slide.", deck), "notes")
        self.assertEqual(await route("Quote the original wording", doc), "extract")
        self.assertEqual(
            await route("Make it shorter", deck, "compose", {"text": "Write a poem", "files": []}),
            "chat",
        )
        self.assertEqual(
            await route("Make this sound more polite: send me that report now", doc, "compose"),
            "chat",
        )
        self.assertEqual(
            await route("Summarize this:\nAn article about the PPT project.", deck, "notes"), "chat"
        )
        self.assertEqual(await route("can you explain this ppt to me", deck), "overview")
        self.assertEqual(await route("Walk me through the whole presentation", deck), "overview")
        self.assertEqual(await route("what is this deck about?", deck), "overview")
        self.assertEqual(
            await route("Translate this file to French: page 2", deck, "compose"), "compose"
        )
        self.assertEqual(
            await route("Turn the material into practice questions", doc, "compose"), "compose"
        )
        self.assertEqual(
            await route("Can you help me revise the whole thing?", deck, "notes"), "notes"
        )
        self.assertEqual(await route("Give me notes on slide #42", deck, "notes"), "explain")
        self.assertEqual(await route("Explain page 12", deck, "chat"), "explain")
        self.assertEqual(await route("What's the amount in this file?", doc, "chat"), "explain")
        self.assertEqual(await route("Tell me a joke", doc, "chat"), "chat")
        self.assertEqual(await route("What color is it?", photo, "vision"), "vision")
        self.assertEqual(await route("How much?", doc, "vision"), "explain")
        self.assertEqual(await route("Anything", doc, "bogus"), "explain")
        self.assertEqual(await route("Anything", photo, "fail"), "vision")
        self.assertEqual(await route("Anything", doc, "fail"), "explain")
        self.assertEqual(await route("Explain slide 5 in this ppt", deck, "overview"), "explain")
        self.assertEqual(await route("Explain BERT from this ppt", deck, "explain"), "explain")
        self.assertEqual(await route("Explain this ppt", [*deck, *doc], "overview"), "explain")
        pdf = {"id": "report", "name": "Brief.pdf", "visual": 0}
        prior = [
            {"role": "user", "files": [pdf, {"id": "removed"}], "text": "private question"},
            {"role": "assistant", "text": "private answer"},
            {"role": "user", "files": [pdf], "text": "Who manages the grant on page 2?"},
            {"role": "assistant", "text": "Asha manages it.", "cites": []},
        ]
        context = router.document_context(prior, ["report"])
        self.assertEqual(len(context["turns"]), 1)
        self.assertNotIn("private", str(context))
        self.assertEqual(router.document_context(prior, [])["turns"], [])
        self.assertEqual(
            await route("How much did her team approve?", [pdf], "chat", context), "explain"
        )
        self.assertEqual(await route("Make it shorter", [pdf], "chat", context), "compose")
        self.assertTrue(router.coding("def square(n): return n*n"))

    async def test_reading(self):
        self.assertEqual(len((await parse_file(b"sample\n" * 60, "txt"))["pages"]), 2)
        with self.assertRaises(LocalError):
            await parse_file(b"\xff", "txt")
        self.assertEqual(len(split([("A", "x" * 2160)])), 3)

    async def test_models(self):
        with patch.object(ollama, "_transport", httpx.MockTransport(model)):
            library = await ollama.catalog(True)
            self.assertEqual(len(library["choices"]), 2)
            self.assertTrue(library["embedReady"])
            self.assertEqual(ollama.pick_model(library, "vision")["name"], "gemma4:12b")
            prefs = {"code": "local-coder:4b", "vision": "local-coder:4b"}
            self.assertEqual(ollama.pick_model(library, "code", prefs)["name"], prefs["code"])
            with self.assertRaises(LocalError):
                ollama.pick_model(library, "vision", prefs)
            self.assertFalse(ollama.local({"name": "cloud-model"}))
            self.assertFalse(ollama.local({"remote_host": "remote"}))
            self.assertEqual(len((await ollama.embeddings(["example"]))[0]), 768)
            self.assertEqual(await ollama.complete([], quiet), "Sample answer.")

    async def test_sources(self):
        quote = "The renewal budget is 350 euros."
        docs = [
            {"name": "Notes", "file": "a", "loc": "Page 2", "text": quote, "vec": [0, 1]},
            {
                "name": "Tasks",
                "file": "b",
                "loc": "Slide 5",
                "text": "Dina owns the printer contract.",
                "vec": [1, 0],
            },
        ]
        self.assertEqual(rank(docs, "renewal budget")[0]["file"], "a")
        self.assertEqual(rank(docs, "Who manages toner?", [1, 0])[0]["file"], "b")
        self.assertFalse(rank(docs, "Norway temperature"))
        self.assertFalse(
            evidence(docs, [{"id": 0, "quote": quote}, {"id": 1, "quote": docs[1]["text"]}])
        )
        self.assertFalse(supported_numbers("35 euros", quote))

        async def embed(*args, **kwargs):
            raise OSError("offline")

        async def test(claim, verdict, source=quote):
            async def generate(messages):
                return {"items": [{"id": 1, "quote": source, "claim": claim}], "supported": verdict}

            return await grounded("renewal budget", {}, docs, "explain", quiet, generate, embed)

        self.assertIn("Checked explanation", (await test(quote, [1]))["kind"])
        self.assertIn("Source extracts", (await test("351 euros", [1]))["kind"])
        self.assertIn("Source extracts", (await test(quote, []))["kind"])
        self.assertEqual((await test(quote, [1], "Wrong quote"))["text"], INSUFFICIENT)

    async def test_hundred_slides(self):
        file = {"name": "unit.pptx", "meta": "100 sections · Hybrid"}
        rows = [
            {
                "name": file["name"],
                "file": "a",
                "loc": f"Slide {i}",
                "text": "Repeated notes on battery charging",
            }
            for i in range(1, 101)
        ]
        rows[96]["text"] = "Unique source: lithium ion transport"
        self.assertEqual(rank(rows, 'battery "ion transport"')[0]["loc"], "Slide 97")
        self.assertEqual(len(rank(rows, "Slides 90–95")), 6)
        self.assertEqual(len(rank(rows, "Compare slides 4 and 8")), 2)
        self.assertFalse(rank(rows, "Page 101"))
        rows[0]["text"] = "Specific material for revision. " * 20
        notes = await study_notes(file, rows, "notes", quiet, None)
        self.assertEqual(len(notes["cites"]), 100)
        self.assertIn("1 longer passages", notes["text"])

        async def teach(messages, emit):
            self.assertLessEqual(len(json.loads(messages[-1]["content"])["sources"]), 16)
            emit({"delta": "## Example"})

        result = await explain_deck(file, rows, "explain this ppt", quiet, teach)
        self.assertEqual(len(result["cites"]), 100)
        self.assertIn("100/100 slides", result["kind"])
