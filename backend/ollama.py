"""Local Ollama discovery, embeddings and streamed responses."""

import asyncio
import json
import math
from contextlib import asynccontextmanager
from functools import partial

import httpx

from .config import EMB, MODEL, LocalError, check

_capabilities = {}
# Invalid or unavailable local replies can fall back to keywords or source text.
MODEL_ERRORS = (LocalError, OSError, KeyError, IndexError, ValueError, TypeError, AttributeError)
BASE = "http://127.0.0.1:11434/api/"
_transport = None


@asynccontextmanager
async def request(endpoint, payload=None):
    timeout = {"tags": 4, "show": 10}.get(endpoint, 600)
    try:
        async with (
            httpx.AsyncClient(trust_env=False, timeout=timeout, transport=_transport) as client,
            client.stream("POST" if payload else "GET", BASE + endpoint, json=payload) as response,
        ):
            response.raise_for_status()
            yield response
    except httpx.HTTPError as exc:
        raise LocalError(
            "Local model unavailable. Start Ollama and run python sentinel.py --check.", 503
        ) from exc


async def call(endpoint, payload=None):
    async with request(endpoint, payload) as response:
        return json.loads(await response.aread())


def local(item):
    return not (
        item.get("remote_host")
        or item.get("remote_model")
        or any("cloud" in str(item.get(k, "")).lower() for k in ("name", "model"))
    )


async def catalog(refresh=False):
    try:
        tags = [
            tag
            for tag in (await call("tags"))["models"]
            if isinstance(tag.get("name"), str) and local(tag)
        ]
    except (LocalError, KeyError, ValueError, TypeError, AttributeError):
        return {"online": False, "choices": [], "embedReady": False}
    choices = []
    embed = False
    unavailable = 0
    for name in _capabilities.keys() - {t["name"] for t in tags}:
        del _capabilities[name]

    async def inspect(tag):
        nonlocal unavailable
        name = tag["name"]
        digest = tag.get("digest")
        cached = _capabilities.get(name)
        if not refresh and digest and cached and cached[0] == digest:
            return cached[1]
        try:
            info = await call("show", {"model": name})
            if not local(info):
                _capabilities.pop(name, None)
                return []
            caps = info["capabilities"]
            if not isinstance(caps, list):
                raise TypeError()
            _capabilities[name] = (digest, caps)
            return caps
        except (LocalError, KeyError, ValueError, TypeError, AttributeError):
            _capabilities.pop(name, None)
            unavailable += 1
            return []

    for i in range(0, len(tags), 4):
        group = tags[i : i + 4]
        verified = await asyncio.gather(*(inspect(t) for t in group))
        for tag, caps in zip(group, verified):
            name = tag["name"]
            if name in (EMB, EMB + ":latest") and "embedding" in caps:
                embed = True
            if "completion" in caps:
                choices.append(
                    {
                        "name": name,
                        "bytes": tag.get("size", 0),
                        "vision": "vision" in caps,
                        "thinking": "thinking" in caps,
                    }
                )
    default = next(
        (m["name"] for m in choices if m["name"] in (MODEL, MODEL + ":latest")),
        choices[0]["name"] if choices else "",
    )
    return {
        "online": True,
        "choices": choices,
        "embedReady": embed,
        "unavailable": unavailable,
        "defaultName": default,
    }


def pick_model(library, task, preferences=None):
    prefs = preferences or {}
    explicit = prefs.get(task) or (task != "vision" and prefs.get("chat"))
    preferred = explicit or prefs.get("chat") or library.get("defaultName")
    allowed = [m for m in library["choices"] if task != "vision" or m["vision"]]
    model = next((m for m in allowed if m["name"] == preferred), None)
    check(
        not explicit or model,
        "That model is unavailable or incompatible. Refresh models in Settings and choose another.",
    )
    check(
        allowed,
        "Photo analysis needs a local vision model. Install one in Ollama and refresh Settings."
        if task == "vision"
        else "No local chat model is available. Start Ollama and refresh models in Settings.",
        503,
    )
    return model or allowed[0]


def generator_for(model):
    return partial(complete, model=model)


async def embeddings(texts, query=False):
    out = []
    prefix = "search_query: " if query else "search_document: "
    for i in range(0, len(texts), 16):
        batch = [prefix + t for t in texts[i : i + 16]]
        vectors = (await call("embed", {"model": EMB, "input": batch})).get("embeddings", [])
        check(len(vectors) == len(batch), "Incomplete embeddings.", 503)
        for vec in vectors:
            check(
                len(vec) == (384 if EMB == "minilm:local" else 768)
                and all(map(math.isfinite, vec)),
                "Unexpected embedding dimensions.",
                503,
            )
            out.append(vec)
    return out


async def complete(messages, emit=None, limit=1200, model=None):
    model = model or {"name": MODEL, "thinking": MODEL.startswith("gemma4:")}
    stream = emit is not None
    payload = {
        "model": model["name"],
        "messages": messages,
        "stream": stream,
        "options": {
            "num_ctx": 8192,
            "temperature": 0.35 if stream else 0,
            "num_predict": 4096 if stream else limit,
        },
    }
    if model.get("thinking"):
        payload["think"] = False
    if not stream:
        payload["format"] = "json"
        reply = await call("chat", payload)
        try:
            obj = json.loads(reply["message"]["content"])
            return obj if isinstance(obj, dict) else {}
        except (KeyError, TypeError, ValueError):
            return {}
    done = False
    chunks = []
    async with request("chat", payload) as response:
        async for line in response.aiter_lines():
            if not line.strip():
                continue
            packet = json.loads(line)
            check(
                not packet.get("error"),
                "The local model stopped before completing the response.",
                502,
            )
            done = done or packet.get("done")
            delta = packet.get("message", {}).get("content")
            if delta:
                chunks.append(delta)
                emit({"delta": delta})
    text = "".join(chunks)
    check(done and text.strip(), "The local model stopped before completing the response.", 502)
    return text
