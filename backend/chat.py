"""Request routing, selected-file context, generation and history."""

import asyncio
from datetime import UTC, datetime

from database import storage as db

from . import prompts, router
from .config import bounded, check, now
from .notes import explain_deck, study_notes
from .ollama import catalog, generator_for, pick_model
from .retrieval import grounded
from .search import normalize

MODES = ("auto", "chat", "extract", "explain", "vision", "notes", "compose", "overview")


def chat_messages(question, prior):
    memory = []
    remaining = 7500
    for i in range(len(prior) - 2, -1, -2):
        pair = prior[i : i + 2]
        if pair[0].get("files"):
            continue
        turn = [
            {
                "role": m["role"],
                "content": router.excerpt(m["text"], 1800 if m["role"] == "user" else 3600),
            }
            for m in pair
        ]
        size = sum(len(m["content"]) for m in turn)
        if size > remaining or len(memory) >= 12:
            break
        remaining -= size
        memory[:0] = turn
    instruction = prompts.CHAT + datetime.now(UTC).date().isoformat() + "."
    return [
        {"role": "system", "content": instruction},
        *memory,
        {"role": "user", "content": question},
    ]


async def vision_messages(question, chat, selected, context, prior):
    check(
        len(selected) <= 2 and all(f["visual"] for f in selected),
        "Select one or two photos only for visual analysis.",
    )
    photos = await asyncio.gather(
        *(
            db.one("SELECT photo FROM files WHERE id=%s AND chat=%s", f["id"], chat)
            for f in selected
        )
    )
    messages = [{"role": "system", "content": prompts.PHOTO}]
    if context.get("files") and context.get("mode") == "vision":
        messages.extend(
            [
                {"role": "user", "content": context["text"][:500]},
                {"role": "assistant", "content": prior[-1]["text"][:1500]},
            ]
        )
    messages.append({"role": "user", "content": question, "images": [r["photo"] for r in photos]})
    return messages


async def respond(chat, data, emit, user_id):
    question = data.get("question")
    question = question.strip() if isinstance(question, str) else ""
    check(bounded(question, 5000), "Enter a question up to 5,000 characters.")
    requested = data.get("mode") if data.get("mode") is not None else "auto"
    ids = data.get("files")
    files = await db.files_for(chat)
    by_id = {f["id"]: f for f in files}
    check(
        isinstance(ids, list)
        and len(ids) <= 8
        and all(isinstance(i, str) and i in by_id for i in ids)
        and len(set(ids)) == len(ids),
        "Select files belonging to this chat.",
    )
    check(
        requested in MODES,
        "This version of SENTINEL does not support that request. Refresh the page and try again.",
    )
    check(
        requested != "auto" or ids or not files or not router.references_file(question, files),
        "Select the saved file above your message, then send again. You don’t need to upload it again.",
    )
    prior = await db.history(chat)
    selected = [by_id[i] for i in ids]
    context = router.document_context(prior, ids)
    library = await catalog()
    prefs = data.get("preferences") if isinstance(data.get("preferences"), dict) else {}
    mode = requested
    if requested == "auto":
        classifier = None
        if ids and library["choices"]:
            task = "chat" if all(f["visual"] for f in selected) else "files"
            classifier = generator_for(pick_model(library, task, prefs))
        mode = await router.resolve_mode(question, selected, context, emit, classifier)
    deck = len(selected) == 1 and router.is_deck(selected[0])
    notes = mode == "notes"
    overview = mode == "overview" or (
        deck and mode == "explain" and router.wants_overview(question)
    )
    if overview:
        check(deck, "Select a single presentation or PDF to explain.")
    use_files = mode != "chat" and bool(ids)
    vision = mode == "vision"
    if vision:
        check(use_files, "Select one or two photos for visual analysis.")
    if mode == "compose":
        check(use_files, "Select a file to use as the source.")
    if requested == "auto" and not use_files and ids:
        emit({"status": "Using your message only", "textOnly": True})
    if notes:
        check(deck, "Select one presentation or PDF for study notes.")
    task = (
        "vision"
        if vision
        else "files"
        if use_files
        else "code"
        if router.coding(question)
        else "chat"
    )
    model = None if notes and not library["choices"] else pick_model(library, task, prefs)
    generate = generator_for(model) if model else None
    if model:
        emit({"status": "Using " + model["name"] + "…"})
    if notes or overview:
        rows = await db.rows_for(chat, ids, False)
        read = explain_deck if overview else study_notes
        result = await read(selected[0], rows, question, emit, generate)
    elif use_files and not vision:
        rows = await db.rows_for(chat, ids)
        result = (
            await grounded(question, context, rows, mode, emit, generate)
            if rows
            else {
                "kind": "No text recovered",
                "text": "There is no readable text here. Choose Photo analysis for visual questions.",
                "cites": [],
            }
        )
    else:
        messages = (
            await vision_messages(question, chat, selected, context, prior)
            if vision
            else chat_messages(question, prior)
        )
        if prefs.get("detail") == "short":
            messages[0]["content"] += (
                " Give a concise answer. Lead with the result and include only essential details."
            )
        if prefs.get("detail") == "detailed":
            messages[0]["content"] += (
                " Explain the main points in depth, step by step, with relevant examples and clear headings."
            )
        text = await generate(messages, emit)
        result = {
            "text": text,
            "cites": [],
            "kind": "Photo analysis · Verify visual details"
            if vision
            else "General chat · Generated locally",
        }
    sources = [{"id": f["id"], "name": f["name"]} for f in selected] if use_files else []
    assistant = dict(role="assistant", **result)
    if model:
        assistant["model"] = model["name"]
    pair = [{"role": "user", "text": question, "files": sources, "mode": mode}, assistant]
    async with db.transaction() as execute:
        for message in pair:
            await execute(
                "INSERT INTO messages(chat,body) VALUES(%s,%s)", chat, prompts.encode(message)
            )
        await execute(
            "UPDATE chats SET updated=%s,title=CASE WHEN title='New chat' THEN %s ELSE title END WHERE id=%s",
            now(),
            normalize(question)[:64],
            chat,
        )
    emit({"pair": pair, "list": await db.chats(user_id)})
