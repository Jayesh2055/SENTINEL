"""Loopback-only HTTP API for the existing React client."""

import asyncio
import json
import time
import unicodedata
from contextlib import asynccontextmanager, suppress
from urllib.parse import unquote
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.requests import ClientDisconnect

from database import storage as db

from . import auth
from .chat import respond
from .config import (
    FORMATS,
    FRONTEND_DIR,
    LIMIT,
    ORIGIN,
    LocalError,
    bounded,
    check,
    error_text,
    now,
)
from .ingest import ingest
from .ollama import catalog
from .prompts import encode

HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(),microphone=(),geolocation=()",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'",
}
ASSETS = {
    "/": ("index.html", "text/html"),
    "/ui.js": ("ui.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
job = asyncio.Lock()
rate = 0
window = 0


@asynccontextmanager
async def lifespan(app):
    await db.open_db()
    try:
        yield
    finally:
        await db.close_db()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


async def read_body(request, max_size):
    check(int(request.headers.get("content-length", "0")) <= max_size, "Request too large.", 413)
    buf = bytearray()
    async with asyncio.timeout(30):
        async for part in request.stream():
            check(len(buf) + len(part) <= max_size, "Request too large.", 413)
            buf.extend(part)
    return buf


def parse(buf):
    try:
        data = json.loads(buf or b"{}")
        check(isinstance(data, dict), "Request rejected.")
        return data
    except (ValueError, RecursionError):
        raise LocalError("Request rejected.") from None


class JobStream(StreamingResponse):
    """Keep the single local job slot until completion or client disconnect."""

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                await self.body_iterator.aclose()
            finally:
                job.release()


async def upload_while_connected(request, work):
    # The entire body was read already. The next message is the disconnect.
    disconnect = asyncio.create_task(request.receive())
    upload = asyncio.create_task(work)
    try:
        await asyncio.wait((upload, disconnect), return_when=asyncio.FIRST_COMPLETED)
        if disconnect.done() and not upload.done():
            raise ClientDisconnect()
        return await upload
    finally:
        for task in (disconnect, upload):
            if not task.done():
                task.cancel()
        await asyncio.gather(disconnect, upload, return_exceptions=True)


def stream_job(work):
    queue = asyncio.Queue()

    async def produce():
        try:
            await work(queue.put_nowait)
        except Exception as exc:  # noqa: BLE001 - Only expose explicit public error messages.
            queue.put_nowait({"error": error_text(exc)})
        finally:
            queue.put_nowait(None)

    async def events():
        task = asyncio.create_task(produce())
        try:
            while (packet := await queue.get()) is not None:
                yield encode(packet) + "\n"
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return JobStream(events(), media_type="application/x-ndjson; charset=utf-8")


async def chat_action(request, url, user_id):
    headers = request.headers
    buf = await read_body(request, LIMIT if url == "/upload" else 40000)
    data = {"chat": headers.get("x-chat")} if url == "/upload" else parse(buf)
    if url == "/new":
        chat = str(uuid4())
        async with db.transaction() as execute:
            await execute(
                "INSERT INTO chats(id,title,updated) VALUES(%s,%s,%s)", chat, "New chat", now()
            )
            await execute("INSERT INTO chat_owners(chat_id,user_id) VALUES(%s,%s)", chat, user_id)
        return await db.view(chat, user_id)
    chat = data.get("chat")
    check(
        isinstance(chat, str)
        and await db.one(
            "SELECT chat_id FROM chat_owners WHERE chat_id=%s AND user_id=%s", chat, user_id
        ),
        "Open an existing chat.",
        404,
    )
    if url == "/open":
        return await db.view(chat, user_id)
    if url == "/delete":
        await db.run("DELETE FROM chats WHERE id=%s", chat)
        return {"list": await db.chats(user_id)}
    if url == "/pin":
        await db.run("UPDATE chats SET pin=1-pin WHERE id=%s", chat)
    elif url == "/rename":
        check(bounded(data.get("title"), 100), "Use a title of 1 to 100 characters.")
        await db.run("UPDATE chats SET title=%s WHERE id=%s", data["title"].strip(), chat)
    elif url == "/remove":
        check(isinstance(data.get("file"), str), "Choose a file.")
        await db.run("DELETE FROM files WHERE id=%s AND chat=%s", data["file"], chat)
    elif url == "/upload":
        name = "".join(
            c
            for c in unquote(headers.get("x-name", ""))
            if c not in "/\\" and unicodedata.category(c) not in ("Cc", "Cf")
        )[:180]
        if headers.get("x-visual-scan") == "1":

            async def scan(emit):
                def progress(status):
                    emit({"status": status})

                progress("Rendering slides and reading embedded text…")
                emit(
                    await ingest(
                        chat,
                        name,
                        buf,
                        user_id,
                        progress,
                        {"vision": unquote(headers.get("x-vision-model", ""))},
                    )
                )

            return stream_job(scan)
        return await upload_while_connected(request, ingest(chat, name, buf, user_id))
    elif url == "/ask":

        async def ask(emit):
            emit({"status": "Working locally"})
            await respond(chat, data, emit, user_id)

        return stream_job(ask)
    else:
        raise LocalError("Endpoint unavailable.", 404)
    return await db.view(chat, user_id)


async def handle(request):
    global rate, window
    h = request.headers
    url = request.url.path
    check(h.get("host") == ORIGIN.split("//")[1], "Host rejected.", 403)
    if request.method == "GET" and url in ASSETS:
        name, mime = ASSETS[url]
        return Response((FRONTEND_DIR / name).read_bytes(), media_type=mime)
    check(
        request.method == "POST" and h.get("origin") == ORIGIN and h.get("x-sentinel") == "local",
        "Request rejected.",
        403,
    )
    if time.monotonic() - window > 60:
        window = time.monotonic()
        rate = 0
    rate += 1
    check(rate <= 150, "Please wait a minute before trying again.", 429)
    if url in ("/auth/login", "/auth/register", "/auth/reset"):
        data = parse(await read_body(request, 4096))
        response = Response()
        result = await auth.authenticate(request, response, url[6:], data)
        return JSONResponse(
            result,
            headers={"Set-Cookie": response.headers["set-cookie"]}
            if "set-cookie" in response.headers
            else {},
        )
    user = await auth.current_user(request)
    check(
        user and (not h.get("x-sentinel-account") or h["x-sentinel-account"] == user["id"]),
        "Session ended. Please sign in again.",
        401,
    )
    if url in ("/lock", "/session"):
        response = JSONResponse({"ok": True})
        if url == "/lock":
            await auth.sign_out(request, response)
        return response
    if url == "/state":
        library = await catalog(h.get("x-refresh-models") == "1")
        model = library.get("defaultName", "")
        return {
            "user": user,
            "list": await db.chats(user["id"]),
            "model": model,
            "chatReady": bool(model),
            "embedReady": library["embedReady"],
            "models": library["choices"],
            "ollamaOnline": library["online"],
            "unavailableModels": library.get("unavailable", 0),
            "formats": FORMATS,
        }
    check(not job.locked(), "A local job is running. Wait for it to finish.", 409)
    await job.acquire()
    result = None
    try:
        result = await chat_action(request, url, user["id"])
        return result
    finally:
        if not isinstance(result, StreamingResponse):
            job.release()


@app.api_route("/{path:path}", methods=["GET", "POST", "HEAD", "OPTIONS", "PUT", "PATCH", "DELETE"])
async def dispatch(request: Request):
    try:
        response = await handle(request)
        if not isinstance(response, Response):
            response = JSONResponse(response)
    except ClientDisconnect:
        response = Response(status_code=499)
    except Exception as exc:  # noqa: BLE001 - Only expose explicit public error messages.
        response = JSONResponse(
            {"error": error_text(exc)}, status_code=exc.code if isinstance(exc, LocalError) else 500
        )
    response.headers.update(HEADERS)
    return response
